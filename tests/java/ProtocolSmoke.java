import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;
import io.github.mjtb49.strongholdtrainer.eyeinside.BackendCapabilities;
import io.github.mjtb49.strongholdtrainer.eyeinside.BackendCapabilities.FilterCore;
import io.github.mjtb49.strongholdtrainer.eyeinside.BeliefDigest;
import io.github.mjtb49.strongholdtrainer.eyeinside.ParticleSettings;
import io.github.mjtb49.strongholdtrainer.eyeinside.ParticleSettings.Field;

import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Map;

import static io.github.mjtb49.strongholdtrainer.eyeinside.ParticleSettings.*;

/** Run with python tools/test_java.py. Uses the same Gson and Java API as the mod. */
public final class ProtocolSmoke {
    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static Field field(FilterCore core, String key) {
        return core.fields.stream().filter(f -> key.equals(f.key)).findFirst()
                .orElseThrow(() -> new AssertionError("Missing field " + key));
    }

    private static JsonObject find(JsonArray array, String key, String value) {
        for (JsonElement item : array) {
            JsonObject obj = item.getAsJsonObject();
            if (value.equals(obj.get(key).getAsString())) return obj;
        }
        throw new AssertionError("Missing " + value);
    }

    private static void digest(JsonObject raw) throws Exception {
        BeliefDigest result = BeliefDigest.fromJson(raw);
        check(result.runs == 3 && result.repeated && !result.paused, "Repetition state");
        check(result.error == null && result.evidenceEss > 0, "Missing evidence");
        check(result.threads == 2 && result.rounds.size() == 1 && result.rounds.get(0) == 256,
                "Actual sampler settings");
        for (Map.Entry<String, JsonElement> entry : raw.getAsJsonObject("subtree_portal_prob").entrySet()) {
            String key = entry.getKey();
            long hash = Long.parseUnsignedLong(key);
            check(result.forward(hash).probability == entry.getValue().getAsDouble(),
                    "Forward probability " + hash);
            check(result.backtrack(hash).probability == raw.getAsJsonObject("backtrack_prob")
                    .get(key).getAsDouble(), "Backtrack probability " + hash);
            JsonElement se = raw.getAsJsonObject("standard_error").get(key);
            Double parsed = result.forward(hash).standardError;
            check(se.isJsonNull() ? parsed == null : parsed == se.getAsDouble(), "Door SE " + hash);
        }
        check(result.forward(42000000294L) != null, "No prediction for visited first room");
        raw.getAsJsonObject("subtree_portal_prob").addProperty("18446744073709551615", .25);
        check(BeliefDigest.fromJson(raw).forward(-1L).probability == .25, "Unsigned hash");
        raw.remove("side_branch_prob");
        check(BeliefDigest.fromJson(raw).sideBranch(-1L) == null, "Older digest invented a branch");
        JsonObject sides = new JsonObject();
        raw.add("side_branch_prob", sides);
        sides.addProperty("18446744073709551615", .1);
        raw.getAsJsonObject("subtree_portal_prob").addProperty("3", .15);
        raw.getAsJsonObject("subtree_portal_prob").addProperty("4", .75);
        BeliefDigest split = BeliefDigest.fromJson(raw);
        check(split.partition(java.util.Set.of(3L,4L)).sides() == .1, "Missing branch total");
        check(split.partition(java.util.Set.of(3L)) == null, "Renormalized incomplete tree");
        check(split.partition(java.util.Set.of(-1L,4L)) == null, "Internal node counted twice");
        sides.addProperty("18446744073709551615", .26);
        try {
            BeliefDigest.fromJson(raw);
            throw new AssertionError("Side probability larger than subtree accepted");
        } catch (io.github.mjtb49.strongholdtrainer.eyeinside.BackendException expected) {
            // The whole digest is inconsistent.
        }
    }

    private static void unavailableCore(JsonObject original, ParticleSettings saved) throws Exception {
        JsonObject wire = new JsonParser().parse(original.toString()).getAsJsonObject();
        JsonArray onlyBaseline = new JsonArray();
        onlyBaseline.add(find(wire.getAsJsonArray("cores"), "id", "baseline"));
        wire.add("cores", onlyBaseline);
        JsonObject errors = new JsonObject();
        errors.addProperty("mock_enum", "Library could not load");
        errors.addProperty("baseline", "Conflicting custom core was ignored");
        wire.add("core_errors", errors);
        BackendCapabilities caps = BackendCapabilities.parse(wire);
        check(caps.defaultCore.unavailableReason == null, "Conflict hid the bundled core");
        ParticleSettings missing = new ParticleSettings(caps, saved.snapshot());
        check("Library could not load".equals(missing.core.unavailableReason), "Lost error reason");
        check("mock_enum".equals(missing.payload().get("core").getAsString()),
                "Silently switched away from missing core");
        wire.add("cores", new JsonArray());
        wire.remove("core_errors");
        caps = BackendCapabilities.parse(wire);
        ParticleSettings fresh = new ParticleSettings(caps, new JsonObject());
        check(caps.cores.isEmpty() && fresh.core.unavailableReason != null
                && "baseline".equals(fresh.payload().get("core").getAsString()),
                "Empty installation lost the default selection");
        ParticleSettings empty = new ParticleSettings(caps, missing.snapshot());
        ParticleSettings restored = new ParticleSettings(BackendCapabilities.parse(original), empty.snapshot());
        check("mock_enum".equals(restored.core.id) && restored.core.unavailableReason == null
                && "b".equals(restored.value(restored.core, field(restored.core, "strategy")).getAsString()),
                "Reinstall lost selection or overrides");
    }

    public static void main(String[] args) throws Exception {
        JsonObject input = new JsonParser().parse(new InputStreamReader(System.in,
                StandardCharsets.UTF_8)).getAsJsonObject();
        digest(input.getAsJsonObject("digest"));
        JsonObject wire = input.getAsJsonObject("caps");
        BackendCapabilities actual = BackendCapabilities.parse(wire);
        check(actual.findModel("short_sighted", "eye_belief").available, "Unavailable model");
        ParticleSettings draft = new ParticleSettings(actual, new JsonObject());
        FilterCore first = draft.core;
        check("baseline".equals(first.id) && draft.payload().getAsJsonObject("cores").size() == 0,
                "Initial defaults must not be explicit");
        Field pilot = field(first, "pilot_particles"), last = field(first, "final_particles");
        check(pilot.dynamic && last.dynamic && draft.value(first, pilot) == null, "Initial Auto");
        check(!field(first, "final_resample").dynamic, "Fixed boolean marked Auto");
        check(THREADS.number("4294967295") != null && THREADS.number("4294967296") == null
                && THREADS.number("0") == null, "Manual thread count outside uint32");
        check(BUDGET.number("0") == null && BUDGET.number("NaN") == null
                && field(first, "min_gamma").number("0") == null && last.number("255") == null,
                "Numeric bounds");
        check(first.fields.stream().allMatch(f -> f.advanced), "Missing advanced flag");
        check(!THREADS.advanced && !SEED.advanced && !BUDGET.advanced
                && !RUNS.advanced && !ANCESTORS.advanced, "Advanced common setting");
        draft.setPaused(true);
        check(!draft.paused(), "Single mode accepted pause");
        draft.setMode("fixed");
        draft.setPaused(true);
        draft.set(null, BUDGET, BUDGET.number("0.51"));
        draft.set(null, SEED, SEED.number("0"));
        draft.set(null, ANCESTORS, ANCESTORS.number("91"));
        draft.set(null, RUNS, RUNS.number("7"));
        draft.set(null, THREADS, THREADS.number("2"));
        draft.set(first, field(first, "multi_steps"), new JsonPrimitive(3));
        draft.set(first, pilot, new JsonPrimitive(333));
        draft.set(first, pilot, null);
        draft.set(first, last, new JsonPrimitive(3000));
        JsonObject output = new JsonObject();
        output.add("model", draft.payload());
        output.add("preview", draft.preview());
        JsonObject preview = draft.preview().getAsJsonObject("overrides");
        check(preview.size() == 1 && preview.get("multi_steps").getAsInt() == 3,
                "Auto preview must omit dynamic overrides");

        // Simulate a replacement core and a second installation without touching installed files.
        draft.set(first, field(first, "max_gamma"), new JsonPrimitive(5));
        draft.set(first, field(first, "resample_threshold"), new JsonPrimitive(1));
        JsonArray cores = wire.getAsJsonArray("cores");
        JsonObject updated = find(cores, "id", first.id);
        updated.addProperty("version", "next");
        JsonArray fields = updated.getAsJsonArray("fields");
        find(fields, "key", "pilot_rounds").addProperty("default", 8);
        find(fields, "key", "multi_steps").addProperty("default", 9);
        find(fields, "key", "max_gamma").addProperty("key", "other_gamma");
        JsonObject changed = find(fields, "key", "resample_threshold");
        changed.addProperty("type", "int");
        changed.addProperty("default", 1);
        changed.addProperty("min", 0);
        cores.add(new JsonParser().parse("{\"id\":\"mock_enum\",\"name\":\"Mock\",\"version\":\"2\","
                + "\"fields\":[{\"key\":\"strategy\",\"type\":\"enum\",\"label\":\"Strategy\","
                + "\"default\":\"a\",\"options\":[{\"id\":\"a\",\"label\":\"First\"},"
                + "{\"id\":\"b\",\"label\":\"Second\"}]}]}"));
        BackendCapabilities caps = BackendCapabilities.parse(wire);
        check(!draft.snapshot().has("paused") && !new ParticleSettings(caps, draft.snapshot()).paused(),
                "Pause leaked into persistent settings");
        ParticleSettings loaded = draft.copy(caps);
        check(loaded.paused(), "Core reload lost pause");
        FilterCore newer = loaded.core;
        check("next".equals(newer.version), "Wrong version");
        check(loaded.value(newer, field(newer, "pilot_rounds")).getAsInt() == 8, "Stale default");
        check(loaded.value(newer, field(newer, "multi_steps")).getAsInt() == 3,
                "Override equal to the previous default lost");
        Field auto = field(newer, "pilot_particles");
        check(loaded.inherited(newer, auto) && loaded.lastManual(newer, auto).getAsInt() == 333,
                "Auto or remembered manual choice lost");
        JsonObject restored = loaded.payload().getAsJsonObject("cores").getAsJsonObject(first.id);
        check(restored.size() == 2 && restored.get("multi_steps").getAsInt() == 3
                && restored.get("final_particles").getAsInt() == 3000,
                "Changed types, removed fields or Auto leaked into overrides");
        loaded.core = caps.findCore("mock_enum");
        Field strategy = field(loaded.core, "strategy");
        check(!strategy.advanced, "Legacy field marked advanced");
        check(strategy.valid(new JsonPrimitive("b")) && !strategy.valid(new JsonPrimitive("Second")),
                "Enum must use its stable ID");
        loaded.set(loaded.core, strategy, new JsonPrimitive("b"));
        unavailableCore(wire, loaded);
        JsonObject model = loaded.payload();
        check("mock_enum".equals(model.get("core").getAsString())
                && "b".equals(model.getAsJsonObject("cores").getAsJsonObject("mock_enum")
                .get("strategy").getAsString()), "Independent settings");
        check("fixed".equals(model.get("repetition_mode").getAsString())
                && model.get("runs_per_observation").getAsInt() == 7
                && model.get("min_unique_ancestors").getAsInt() == 91
                && model.get("max_mean_seconds").getAsDouble() == .51
                && model.get("seed").getAsInt() == 0 && model.get("thread_count").getAsInt() == 2
                && model.get("paused").getAsBoolean(), "Settings lost on core switch");
        ParticleSettings subpage = loaded.copy(caps);
        subpage.setMode("continuous");
        check(subpage.paused(), "Switching between repeating modes lost pause");
        subpage.setMode("single");
        subpage.setMode("fixed");
        check(!subpage.paused() && loaded.paused(), "Single mode or draft isolation failed");
        subpage.resetCore();
        check(subpage.payload().getAsJsonObject("cores").has(first.id)
                && !subpage.payload().getAsJsonObject("cores").has("mock_enum")
                && subpage.value(null, SEED).getAsInt() == 0, "Core reset affected another page");
        loaded.resetModel();
        JsonObject reset = loaded.payload();
        check(reset.getAsJsonObject("cores").equals(model.getAsJsonObject("cores"))
                && loaded.core.id.equals("mock_enum"), "Model reset affected a core");
        check(!loaded.paused() && "single".equals(loaded.mode())
                && reset.get("thread_count").getAsInt() == 0 && reset.get("seed").equals(SEED.initial)
                && reset.get(BUDGET.key).equals(BUDGET.initial) && reset.get(RUNS.key).equals(RUNS.initial)
                && reset.get(ANCESTORS.key).equals(ANCESTORS.initial), "Model reset missed settings");
        System.out.print(output);
    }
}

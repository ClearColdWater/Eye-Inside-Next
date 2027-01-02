import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;
import io.github.mjtb49.strongholdtrainer.eyeinside.BackendCapabilities;
import io.github.mjtb49.strongholdtrainer.eyeinside.BeliefDigest;
import io.github.mjtb49.strongholdtrainer.eyeinside.EyeInsideBackend;
import io.github.mjtb49.strongholdtrainer.eyeinside.EyeInsideConfig;
import io.github.mjtb49.strongholdtrainer.eyeinside.EyeInsideSession;
import io.github.mjtb49.strongholdtrainer.eyeinside.ParticleSettings;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

import static io.github.mjtb49.strongholdtrainer.eyeinside.ParticleSettings.BUDGET;
import static io.github.mjtb49.strongholdtrainer.eyeinside.ParticleSettings.RUNS;
import static io.github.mjtb49.strongholdtrainer.eyeinside.ParticleSettings.THREADS;

/** Start the same Python process and loopback connection as the mod, without Minecraft. */
public final class SessionSmoke {
    private static final long FIRST_ROOM = 42000000294L;

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static JsonObject config(ParticleSettings settings, boolean paused) {
        JsonObject config = new JsonObject();
        config.add("environment", new JsonObject());
        settings.setPaused(paused);
        config.add("model", settings.payload());
        return config;
    }

    // A zero target waits for all pending work, including the last in-flight run on pause.
    private static BeliefDigest await(EyeInsideSession session, int target) throws Exception {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(15);
        while (System.nanoTime() < deadline) {
            EyeInsideSession.Update update = session.poll();
            BeliefDigest digest = update.digest;
            if (!update.running || (target > 0 && digest != null && digest.runs >= target)) {
                check(digest != null, "Missing belief digest");
                check(digest.error == null, digest.error);
                check(digest.runs >= target, "Sampling stopped early at " + digest.runs);
                return digest;
            }
            Thread.sleep(15);
        }
        throw new AssertionError("Timed out waiting for sampling");
    }

    private static void exercise(EyeInsideBackend backend) throws Exception {
        BackendCapabilities caps = backend.start();
        EyeInsideSession session = new EyeInsideSession(backend);
        session.selectEnvironment(caps.defaultEnvironment().id);
        session.selectModel(caps.defaultEnvironment().defaultModel().id);
        ParticleSettings draft = new ParticleSettings(caps, new JsonObject());
        draft.setMode("fixed");
        draft.set(null, RUNS, new JsonPrimitive(3));
        draft.set(null, THREADS, new JsonPrimitive(2));
        draft.set(null, BUDGET, new JsonPrimitive(.051));
        for (ParticleSettings.Field field : draft.core.fields) {
            if (field.key.equals("pilot_rounds")) draft.set(draft.core, field, new JsonPrimitive(0));
        }
        check(!session.configure(config(draft, false)).running, "Sampling before begin");

        // Seed 16 attempts a hidden upper right exit (slot 4) but generates
        // no room. It still has a forecast, also seen from the straight exit.
        var initial = session.begin(16, -23, 15, config(draft, false));
        check(initial.mapView.get(42L) == EyeInsideSession.Disclosure.VISITED, "Missing starter");
        var next = session.step(Collections.singletonList(FIRST_ROOM));
        check(next.mapView.get(494826422153510928L) == EyeInsideSession.Disclosure.HIDDEN,
                "Failed placement must look like an unknown room");
        check(session.poll().mapView.isEmpty(), "Poll should not retransmit map geometry");
        BeliefDigest crossing = await(session, 0);
        BeliefDigest.Estimate hidden = crossing.forward(494826422153510928L);
        check(hidden != null && hidden.probability > 0 && hidden.standardError != null,
                "Missing hidden Five Way estimate");
        check(crossing.backtrack(494826422153510924L).probability == hidden.probability,
                "Backtrack omitted the hidden Five Way exit");
        check(crossing.forward(494826422153510927L) == null, "Unattempted exit has a label");

        // Reuse the crossing from test_environment.py. Step immediately, before polling begin.
        session.begin(-1, -23, 15, config(draft, false));
        session.step(Collections.singletonList(FIRST_ROOM));
        BeliefDigest fixed = await(session, 0);
        check(fixed.runs == 3 && fixed.threads == 2 && fixed.observedNodes == 6
                && fixed.rounds.equals(Collections.singletonList(256L)), "Wrong fixed run");
        check(fixed.evidenceEss != null && fixed.evidenceEss > 0 && fixed.forward(FIRST_ROOM) != null
                && fixed.backtrack(FIRST_ROOM).probability == 0, "Missing posterior estimates");

        check(fixed.forward(494826422153510926L) == null, "Visibly absent exit has a label");

        // The two real cores share the budget and repetition policy. Only
        // Baseline has a pilot_rounds override.
        BackendCapabilities.FilterCore astra = caps.findCore("astra-persistent-v58");
        check(astra != null, "Missing Astra Persistent v58");
        {
            check("Astra Persistent v58".equals(astra.name) && astra.name.equals(astra.versionedName()),
                    "Astra display name and tooltip must include the version exactly once");
            draft.core = astra;
            JsonObject values = session.preview(draft.preview()).getAsJsonObject("values");
            check(values.get("final_particles").getAsInt() == 280
                    && values.get("resample_threshold").getAsDouble() == .66, "Astra Auto preview");
            session.configure(config(draft, false));
            BeliefDigest switched = await(session, 0);
            check(astra.name.equals(switched.coreName) && switched.runs == 3 && switched.threads == 2
                    && switched.observedNodes == 6 && switched.rounds.equals(Collections.singletonList(280L))
                    && switched.forward(FIRST_ROOM) != null, "Astra sampling after core switch");
            draft.core = caps.defaultCore;
            session.configure(config(draft, false));
            check(await(session, 0).rounds.equals(fixed.rounds), "Baseline overrides lost on switch");
        }

        draft.setMode("continuous");
        session.configure(config(draft, false));
        BeliefDigest continuous = await(session, 5);
        session.configure(config(draft, true));
        BeliefDigest paused = await(session, 0);
        check(paused.paused && paused.runs >= continuous.runs
                && session.poll().digest.runs == paused.runs, "Failed to pause");

        draft.set(null, BUDGET, new JsonPrimitive(.12));
        JsonObject preview = session.preview(draft.preview()).getAsJsonObject("values");
        check(preview.get("final_particles").getAsInt() == 600
                && session.poll().digest.runs == paused.runs, "Preview changed active run");
        session.configure(config(draft, true));
        BeliefDigest reset = await(session, 0);
        check(reset.observedNodes == 6 && reset.runs == 1
                && reset.rounds.equals(Collections.singletonList(600L)), "Budget change failed");
        check(session.reloadCores().findCore("baseline") != null, "Missing baseline after reload");
        check(await(session, 0).observedNodes == 6, "Reload lost exploration history");

        session.stop();
        check(caps.findEnvironment("far_sighted").config.allFields().size() == 20,"Missing far settings");
        for (var environment : java.util.List.of("short_sighted", "far_sighted")) {
            for (var field : caps.findEnvironment(environment).config.allFields())
                check(field.advanced == !field.id.equals("stop_at_portal"), "Advanced setting " + field.id);
        }
        for (var core : java.util.List.of(caps.defaultCore, astra)) {
            draft.core = core;
            draft.setMode("single");
            session.selectEnvironment("far_sighted");
            var entrance = session.begin(0,-23,15,config(draft,false));
            check(entrance.mapFrontiers.size()==2 && !entrance.mapFrontiers.contains(FIRST_ROOM)
                    && !entrance.mapFrontiers.contains(494826422153510924L), "Nested observation leaves");
            BeliefDigest split = await(session, 0);
            var partition = split.partition(entrance.mapFrontiers);
            check(partition != null && Math.abs(partition.leaves() + partition.sides() - 1) < 1e-9
                    && split.sideBranch(494826422153510924L) != null, "Incomplete map probabilities");
            session.begin(-874772857267191994L,18048,0,config(draft,false));
            long end = 2072793228578730635L;
            var dead = session.events(java.util.List.of(new EyeInsideSession.Event("ENTER", FIRST_ROOM)));
            check(dead.mapFrontiers.contains(end) && dead.mapView.get(end) == EyeInsideSession.Disclosure.DEAD_END,
                    "Missing dead-end class");
            var classified = await(session, 0);
            check(classified.forward(end) != null && classified.forward(end).probability == 0,
                    "Dead-end leaf must have zero portal probability");
            var stricter = config(draft,false);
            stricter.getAsJsonObject("environment").addProperty("DEAD_END",42);
            check(session.configure(stricter).mapView.get(end) == EyeInsideSession.Disclosure.UNRESOLVED,
                    "Dead-end threshold replay");
            session.begin(871,128,128,config(draft,false));
            long emptyWall = 494826422153510927L, wood = 494826422153510924L;
            var before = session.events(java.util.List.of(new EyeInsideSession.Event("ENTER",FIRST_ROOM)));
            check(before.mapFrontiers.contains(emptyWall), "Missing hidden frontier");
            check(before.mapView.get(emptyWall) == EyeInsideSession.Disclosure.HIDDEN,"Missing wall");
            var after = session.events(java.util.List.of(
                    new EyeInsideSession.Event("BREAK_HIDDEN_WALL",emptyWall),
                    new EyeInsideSession.Event("OPEN",wood),
                    new EyeInsideSession.Event("CLOSE",wood)));
            check(!after.mapView.containsKey(emptyWall),"Checked NONE");
            var belief = await(session,0);
            check(belief.forward(emptyWall)==null && belief.forward(wood)!=null,"Wrong frontier");
            var payload = config(draft,false);
            payload.getAsJsonObject("environment").addProperty("WIDTH",0);
            var replay = session.configure(payload);
            check(!replay.mapView.containsKey(emptyWall) && replay.mapView.containsKey(wood),"Lost replay");
            session.stop();
        }
        EyeInsideSession.Update stopped = session.poll();
        check(!stopped.running && stopped.digest == null, "Stale results after stop");
    }

    public static void main(String[] args) throws Exception {
        AtomicBoolean disconnected = new AtomicBoolean();
        EyeInsideConfig config = EyeInsideConfig.load(Path.of(URI.create(args[0])));
        EyeInsideBackend backend = new EyeInsideBackend(config, "session-smoke",
                () -> disconnected.set(true));
        try {
            exercise(backend);
        } finally {
            backend.close();
        }
        check(!disconnected.get(), "Unexpected backend disconnect");
        String errors = new String(Files.readAllBytes(backend.getLogFile()), StandardCharsets.UTF_8);
        check(!errors.contains("Traceback"), errors);
    }
}

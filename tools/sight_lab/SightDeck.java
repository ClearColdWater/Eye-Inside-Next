package io.github.mjtb49.strongholdtrainer.map;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;

import static io.github.mjtb49.strongholdtrainer.map.SightSettings.Gate;

/** Developer-only playback. Angles are measured in msr, after the door penalty. */
final class SightDeck {
    record Trial(String[] fields, Gate gate, double msr) {
        // The adaptive deck separates the two thresholds. Both still label an EXIT observation.
        static Gate observation(Gate gate) { return gate == Gate.COR_SIDE ? Gate.EXIT : gate; }

        static Trial parse(String line) {
            String[] f = line.split(" +");
            if (f.length != 9) throw new IllegalArgumentException(line);
            double msr = Double.parseDouble(f[8]);
            if (!Double.isFinite(msr) || msr <= 0) throw new IllegalArgumentException(line);
            return new Trial(f, Gate.valueOf(f[7]), msr);
        }

        boolean matches(JsonObject label) {
            if (!label.has("scene") || !fields[0].equals(label.get("scene").getAsString())
                    || !fields[6].equals(label.get("path").getAsString())
                    || !observation(gate).name().equals(label.get("gate").getAsString())) return false;
            if (gate == Gate.COR_SIDE && (!label.has("threshold_gate")
                    || !gate.name().equals(label.get("threshold_gate").getAsString()))) return false;
            for (int i=0; i<3; i++) {
                double live = label.get("eye"+"XYZ".charAt(i)).getAsDouble();
                if (Math.abs(live-Double.parseDouble(fields[i+1])) > .001) return false;
            }
            // A door may have been opened since the reference shot.
            return Math.abs(label.get("effective_sr").getAsDouble()*1000-msr) < .0001;
        }
    }

    // Fixed follow-ups run in the supplied order, including after contrary judgments.
    // A repeat launch resumes past the furthest matching answer, even after a correction.
    static int resumeIndex(List<String> lines, Path labels) throws IOException {
        if (!Files.isRegularFile(labels)) return 0;
        var positions = new java.util.HashMap<String,Integer>();
        for (int i=0; i<lines.size(); i++) {
            Trial t = Trial.parse(lines.get(i));
            if (positions.put(t.fields[0], i) != null)
                throw new IllegalArgumentException("Duplicate scene " + t.fields[0]);
        }
        int next = 0;
        try (var reader = Files.newBufferedReader(labels, StandardCharsets.UTF_8)) {
            for (String line; (line=reader.readLine()) != null;) {
                if (line.isBlank()) continue;
                var json = new JsonParser().parse(line).getAsJsonObject();
                if (!json.has("scene") || !json.has("visible")) continue;
                Integer pos = positions.get(json.get("scene").getAsString());
                if (pos != null && pos >= next && Trial.parse(lines.get(pos)).matches(json)) next = pos+1;
            }
        }
        return next == lines.size() ? 0 : next;
    }

    private record Page(int group, Trial trial, Boolean answer, String note) {}
    private final List<List<Trial>> groups;
    private final List<Page> history = new ArrayList<>();
    private final SightSettings settings;
    private final Path labels;
    private long offset;
    private int cursor;

    SightDeck(List<String> lines, SightSettings settings, Path labels) throws IOException {
        this.settings = settings;
        this.labels = labels;
        offset = Files.exists(labels) ? Files.size(labels) : 0;
        var grouped = new LinkedHashMap<Gate,List<Trial>>();
        for (String line : lines) {
            Trial t = Trial.parse(line);
            grouped.computeIfAbsent(t.gate, k -> new ArrayList<>()).add(t);
        }
        groups = List.copyOf(grouped.values());
        begin(0, "");
    }

    private void begin(int group, String note) {
        if (group == groups.size()) {
            history.clear();
            group = 0;
            note = note.isEmpty() ? "回到首组" : note+"，回到首组";
        }
        var pool = groups.get(group);
        double cutoff = 1000/settings.value(pool.get(0).gate);
        history.add(new Page(group, closest(pool,cutoff), null, note));
        cursor = history.size()-1;
    }

    private static Trial closest(List<Trial> options, double target) {
        return options.stream().min(Comparator.comparingDouble(t -> Math.abs(Math.log(t.msr/target)))).orElseThrow();
    }

    Trial current() { return history.get(cursor).trial; }
    String progress() {
        Page page = history.get(cursor);
        return "第 "+(page.group+1)+"/"+groups.size()+" 组  "+page.trial.fields[0]+"  "+page.note;
    }

    // Consume only explicit labels written by the running client since this session started.
    // Skipping a target or judging a different row provides no evidence for this one.
    void readAnswers() throws IOException {
        if (!Files.exists(labels)) return;
        long end = Files.size(labels);
        if (end <= offset) return;
        Boolean last = null;
        try (var in = Files.newInputStream(labels)) {
            in.skipNBytes(offset);
            var reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
            for (String line; (line=reader.readLine()) != null;) {
                if (line.isBlank()) continue;
                var json = new JsonParser().parse(line).getAsJsonObject();
                if (current().matches(json)) last = json.get("visible").getAsBoolean();
            }
        }
        offset = end;
        if (last != null) answer(last);
    }

    void answer(boolean visible) {
        Page page = history.get(cursor);
        if (page.answer != null && page.answer == visible) return;
        history.set(cursor, new Page(page.group, page.trial, visible, page.note));
        // A correction changes the follow-up questions, never the saved labels.
        history.subList(cursor+1,history.size()).clear();
    }

    void previous() { if (cursor>0) cursor--; }

    void next() {
        if (cursor+1 < history.size()) { cursor++; return; }
        Page page = history.get(cursor);
        if (page.answer == null) { begin(page.group+1, ""); return; }
        double no = 0, yes = Double.POSITIVE_INFINITY;
        for (Page p : history) {
            if (p.group != page.group || p.answer == null) continue;
            if (p.answer) yes = Math.min(yes,p.trial.msr);
            else no = Math.max(no,p.trial.msr);
        }
        // Treat this as a search interval only. Recognition is noisy and no setting is fitted.
        var candidates = new ArrayList<Trial>();
        for (Trial t : groups.get(page.group)) if (no < t.msr && t.msr < yes) candidates.add(t);
        if (candidates.isEmpty()) {
            String note = no == 0 ? "上组全能认出，已到最小样本"
                    : !Double.isFinite(yes) ? "上组全认不出，已到最大样本"
                    : String.format(java.util.Locale.ROOT, "上组 %.3f 认不出，%.3f 能认出 (msr)", no, yes);
            begin(page.group+1, note);
            return;
        }
        double target = no == 0 ? yes/4 : !Double.isFinite(yes) ? no*4 : Math.sqrt(no*yes);
        history.add(new Page(page.group, closest(candidates,target), null, "同组复核"));
        cursor++;
    }
}

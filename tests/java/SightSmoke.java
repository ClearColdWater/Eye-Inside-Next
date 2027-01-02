package io.github.mjtb49.strongholdtrainer.map;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;

import static io.github.mjtb49.strongholdtrainer.map.FloorPlan.*;
import static io.github.mjtb49.strongholdtrainer.map.SightCone.*;
import static io.github.mjtb49.strongholdtrainer.map.SightScan.*;
import static io.github.mjtb49.strongholdtrainer.map.SightSettings.Gate;

/** Small subtrees from the seed-352 calibration world. */
public final class SightSmoke {
    private static void near(double actual, double expected) {
        if (Math.abs(actual-expected) > 1e-10 || !Double.isFinite(actual))
            throw new AssertionError(actual+" vs "+expected);
    }
    private static Row find(List<Row> rows, String path, Gate gate) {
        return rows.stream().filter(r -> r.path().equals(path) && r.gate() == gate).findFirst().orElseThrow();
    }

    private static void checkPresets(Path file) throws Exception {
        var entry = new Door(0,1,2095,30,12288,1,0,false,false);
        var model = new SightScan(new FloorPlan(Map.of(), List.of(entry)), List.of(), new SightSettings(), d -> Panel.OPEN);
        for (String facing : List.of("west","north","east","south")) {
            for (String code : List.of("LEF","RIG")) {
                var turn = new Room(1,code,code,facing,1,-12,29,17,5,5,5,false);
                var eye = model.eye(turn,View.ENTER,null);
                near(eye.x(),-9.5); near(eye.y(),31.62); near(eye.z(),19.5);
                var live = new Point(-10.2,31.62,19);
                assert model.eye(turn,View.LIVE,live).equals(live);
            }
            boolean alongX = facing.equals("east") || facing.equals("west");
            var corridor = new Room(2,"Corridor","COR",facing,1,-12,29,17,alongX?7:5,5,alongX?5:7,false);
            Point eye = model.eye(corridor,View.ENTER,null);
            var slots = SightScan.frames(corridor,List.of());
            // The eye lies on the normal of each side opening, 1.5 blocks from the wall.
            for (int i : List.of(1,2)) {
                Face face = slots.get(i).near();
                near(eye.x(),face.center().x()-1.5*face.dx());
                near(eye.z(),face.center().z()-1.5*face.dz());
            }
            near(eye.y(),31.62);
        }
        var views = new java.util.HashMap<String,Point>();
        for (String line : Files.readAllLines(file)) {
            var f = line.split(" +");
            var eye = new Point(Double.parseDouble(f[1]),Double.parseDouble(f[2]),Double.parseDouble(f[3]));
            near(eye.x()-Math.floor(eye.x()),.5);
            near(eye.z()-Math.floor(eye.z()),.5);
            if (views.put(f[0],eye)!=null) throw new AssertionError("Duplicate scene "+f[0]);
        }
        // Seed 352. The physical viewpoint must match the default calculation point.
        var turn = new Room(1,"RightTurn","RIG","east",1,2095,29,12286,5,5,5,false);
        checkEye(model.eye(turn,View.ENTER,null), views.get("p_turn"));
        checkEye(model.eye(turn,View.PEEK,null), views.get("p_peek"));
        var halls = Map.of(
                "s",new Room(2,"Corridor","COR","south",1,6141,25,-4035,5,5,7,false),
                "r",new Room(3,"Corridor","COR","south",1,-2129,20,-2046,5,5,7,false),
                "t",new Room(4,"Corridor","COR","south",1,-2060,26,-2078,5,5,7,false));
        halls.forEach((prefix,hall) -> {
            var eye = model.eye(hall,View.ENTER,null);
            checkEye(eye,views.get(prefix+"_pair"));
            checkEye(eye.add(0,0,-1),views.get(prefix+"_back"));
        });
    }

    private static void checkEye(Point computed, Point preset) {
        near(computed.x(),preset.x()); near(computed.y(),preset.y()); near(computed.z(),preset.z());
    }

    private static void checkWallAndFrames() {
        SightSettings cfg = new SightSettings();
        cfg.set(Gate.EXIT,512);
        cfg.set(Gate.COR_SIDE,512);
        // 10. A failed opening ends at the surface of the stone, one block before a room interior.
        Room hall = new Room(1,"Corridor","COR","south",1,-2060,26,-2078,5,5,7,false);
        Room left = new Room(2,"LeftTurn","LEF","east",2,-2055,26,-2077,5,5,5,false);
        Door side = new Door(1,2,-2055,27,-2075,1,0,false,false);
        Door wall = new Door(2,0,-2053,27,-2078,0,-1,false,false);
        var junction = new SightScan(new FloorPlan(Map.of(1L,hall,2L,left),List.of(side)),List.of(wall),cfg,d -> Panel.OPEN);
        var stone = find(junction.scan(hall,junction.eye(hall,View.ENTER,null)),"左›左",Gate.NONE);
        near(stone.face().center().z(),-2077);
        near(stone.raw(),.01661366134469);
        assert !stone.pass();
        cfg.environmentRules = true;
        // The stone surface is visible around this bend but the inner aperture is occluded.
        var bend = find(junction.scan(hall,junction.eye(hall,View.ENTER,null)),"左›左",Gate.DEAD_END);
        assert bend.pass() && bend.result().equals("死胡同");
        assert bend.face().equals(stone.face());
        near(bend.raw(),stone.raw());
        near(bend.shortAngle(),stone.shortAngle());

        Room right = new Room(1,"RightTurn","RIG","north",1,-2060,26,-2077,5,5,5,false);
        var turns = new SightScan(new FloorPlan(Map.of(1L,right,2L,left),List.of(side)),List.of(wall),cfg,d -> Panel.OPEN);
        Point center = turns.eye(right,View.ENTER,null);
        var one = turns.scan(right,View.LIVE,center);
        assert !find(one,"右›左",Gate.NONE).pass();
        assert find(one,"右›左",Gate.DEAD_END).pass();
        var both = turns.scan(right,View.ENTER,null);
        var seen = find(both,"右›左",Gate.NONE);
        assert seen.pass() && seen.eye().equals(center.add(1,0,0));
        assert seen.raw() > 1./17 && seen.raw() < 1./16;
        assert both.stream().filter(r -> r.path().equals("右›左") && r.gate() == Gate.NONE).count() == 1;
        assert both.stream().noneMatch(r -> r.path().equals("右›左") && r.gate() == Gate.DEAD_END);
        Point hallCenter = junction.eye(hall,View.ENTER,null);
        var hallEntry = junction.scan(hall,View.ENTER,null);
        assert find(hallEntry,"前",Gate.EXIT).eye().equals(hallCenter);
        assert hallEntry.stream().noneMatch(r -> r.path().startsWith("前") && !r.eye().equals(hallCenter));
        Room bendSouth = new Room(2,"RightTurn","RIG","east",2,-2055,26,-2077,5,5,5,false);
        Door southWall = new Door(2,0,-2053,27,-2072,0,1,false,false);
        var sideTurn = new SightScan(new FloorPlan(Map.of(1L,hall,2L,bendSouth),List.of(side)),
                List.of(southWall),cfg,d -> Panel.OPEN);
        var sideView = find(sideTurn.scan(hall,View.ENTER,null),"左›右",Gate.NONE);
        assert sideView.eye().equals(hallCenter.add(0,0,-1));
        assert sideView.raw() > find(sideTurn.scan(hall,hallCenter),"左›右",Gate.NONE).raw();
        assert junction.scan(hall,View.LIVE,hallCenter).equals(junction.scan(hall,hallCenter));
        assert turns.scan(right,View.PEEK,null).equals(turns.scan(right,turns.eye(right,View.PEEK,null)));
        cfg.environmentRules = false;
        assert turns.scan(right,View.ENTER,null).equals(turns.scan(right,center));
        cfg.environmentRules = true;

        // Seed -874772857267191994, chunk (18048, 0), first five-way, lower right.
        Room five = new Room(1,"FiveWay","FIV","south",1,288767,31,7,10,9,11,false);
        Room chest = new Room(2,"ChestCorridor","CHE","west",2,288760,33,7,7,5,5,false);
        Room branch = new Room(3,"Corridor","COR","west",3,288753,33,7,7,5,5,false);
        var west = new FloorPlan(Map.of(1L,five,2L,chest,3L,branch),List.of(
                new Door(1,2,288766,34,9,-1,0,false,false),new Door(2,3,288759,34,9,-1,0,false,false)));
        var sample = new SightScan(west,List.of(new Door(3,0,288752,34,9,-1,0,false,false)),cfg,d -> Panel.OPEN);
        var sampleEye = sample.eye(five,View.ENTER,null);
        var sight = sample.scan(five,sampleEye);
        var combined = sample.scan(five,View.ENTER,null);
        assert find(combined,"前",Gate.EXIT).eye().equals(sampleEye.add(0,1,2));
        assert find(combined,"右下›前›前",Gate.DEAD_END).eye().equals(sampleEye);
        assert sample.scan(five,View.LIVE,sampleEye).equals(sight);
        var coarse = find(sight,"右下›前›前",Gate.DEAD_END);
        assert !find(sight,"右下›前›前",Gate.NONE).pass();
        near(coarse.raw(),find(sight,"右下›前›前",Gate.NONE).raw());
        assert coarse.pass() && coarse.result().equals("死胡同");
        cfg.set(Gate.DEAD_END, 42);
        assert !find(sample.scan(five,sampleEye),"右下›前›前",Gate.DEAD_END).pass();
        cfg.set(Gate.DEAD_END, 43);
        assert find(sample.scan(five,sampleEye),"右下›前›前",Gate.DEAD_END).pass();
        cfg.set(Gate.DEAD_END, 64);
        for (String code : List.of("SMA", "LEF", "RIG", "SPI")) {
            Room last = new Room(4,code,code,"west",4,288748,33,7,5,5,5,false);
            var open = new FloorPlan(Map.of(1L,five,2L,chest,3L,branch,4L,last),List.of(
                    west.doors.get(0),west.doors.get(1),new Door(3,4,288752,34,9,-1,0,false,false)));
            var rows = new SightScan(open,List.of(),cfg,d -> Panel.OPEN).scan(five,sampleEye);
            var group = find(rows,"右下›前›前",Gate.DEAD_END);
            near(group.raw(),coarse.raw());
            assert group.pass() && group.result().equals(code.equals("SMA") ? "死胡同" : "非死胡同");
            var exact = find(rows,"右下›前›前",Gate.type(code));
            near(exact.raw(),.02130079454);
            assert !exact.pass();
        }
        cfg.environmentRules = false;

        // 17 and 18. A centered window preserves symmetry even beyond a second doorway.
        Room turn = new Room(1,"RightTurn","RIG","east",1,2035,9,33,5,5,5,false);
        Door window = new Door(1,2,2037,10,38,0,1,true,false);
        for (boolean crossing : new boolean[]{false,true}) {
            Room first = crossing ? new Room(2,"Square","SQU","south",2,2032,9,38,11,7,11,false)
                    : new Room(2,"Corridor","COR","south",2,2035,9,38,5,5,7,false);
            int z = first.z()+first.d();
            Room second = new Room(3,"Corridor","COR","south",3,2035,9,z,5,5,7,false);
            Room third = new Room(4,"Corridor","COR","south",4,2035,9,z+7,5,5,7,false);
            var plan = new FloorPlan(Map.of(1L,turn,2L,first,3L,second,4L,third),List.of(window,
                    new Door(2,3,2037,10,z,0,1,false,false),new Door(3,4,2037,10,z+7,0,1,false,false)));
            var model = new SightScan(plan,List.of(),cfg,d -> d.narrow() ? Panel.WINDOW : Panel.OPEN);
            var rows = model.scan(turn,model.eye(turn,View.ENTER,null));
            // 20. Both nearby side exits must precede the next level, even for long halls.
            int level = -1;
            for (var row : rows) {
                int depth = plan.rooms.get(row.parent()).depth();
                assert depth >= level;
                level = depth;
            }
            String prefix = crossing ? "右›前›" : "右›前›前›";
            var a = find(rows,prefix+"左",Gate.EXIT);
            var b = find(rows,prefix+"右",Gate.EXIT);
            assert a.effective() > 0 && !a.pass();
            near(a.effective(),b.effective());
            near(a.raw()/a.effective(),2.5);
        }

        // 24 and 25. At the threshold, the remaining half block of jamb masks the next corridor.
        Room cor = new Room(2,"Corridor","COR","south",2,2035,9,38,5,5,7,false);
        var entry = new Door(0,1,2035,10,35,1,0,true,false);
        var exit = new Door(1,2,2037,10,38,0,1,false,false);
        var model = new SightScan(new FloorPlan(Map.of(1L,turn,2L,cor),List.of(entry,exit)),List.of(),cfg,d -> Panel.OPEN);
        var eye = model.eye(turn,View.PEEK,null);
        var peek = model.scan(turn,eye);
        assert peek.stream().noneMatch(r -> r.path().startsWith("右›"));
        near(find(peek,"右",Gate.COR).raw(),0);
        assert find(model.scan(turn,eye.add(.5,0,0)),"右",Gate.COR).raw() > 0;
        var wide = new Door(0,1,2035,10,35,1,0,false,false);
        var open = new SightScan(new FloorPlan(Map.of(1L,turn,2L,cor),List.of(wide,exit)),List.of(),cfg,d -> Panel.OPEN);
        assert find(open.scan(turn,eye),"右",Gate.COR).raw() > 0;
    }

    private static void checkWindowEvidence() {
        // Seed 352, chunk (-128,-128). Looking through a closed door from the turn's threshold.
        var cfg = new SightSettings();
        var turn = new Room(1,"RightTurn","RIG","south",19,-2084,22,-2012,5,5,5,false);
        var hall = new Room(2,"Corridor","COR","west",20,-2091,22,-2012,7,5,5,false);
        var entry = new Door(0,1,-2082,23,-2012,0,1,false,false);
        var window = new Door(1,2,-2085,23,-2010,-1,0,true,false);
        var rock = new Door(2,0,-2088,23,-2007,0,1,false,false);
        var plan = new FloorPlan(Map.of(1L,turn,2L,hall),List.of(entry,window));
        var scan = new SightScan(plan,List.of(rock),cfg,d -> d.narrow() ? Panel.WINDOW : Panel.OPEN);
        var eye = scan.eye(turn,View.PEEK,null);
        var rows = scan.scan(turn,eye);
        var cue = find(rows,"右",Gate.COR);
        near(cue.effective(),.001734466809169553);
        assert cue.pass() && cue.effective()<1/cfg.value(Gate.COR);
        assert cue.evidence().side().equals("左");
        near(cue.evidence().effective(),find(rows,"右›左",Gate.EXIT).effective());
        assert find(rows,"右›左",Gate.EXIT).result().equals("有口");
        // A visible opening does not identify the stone wall behind it.
        assert rows.stream().noneMatch(r -> r.gate()==Gate.NONE && r.pass());
        // At the same eye a blank wall alone gives no type information.
        var blank = new SightScan(plan,List.of(),cfg,d -> Panel.WINDOW);
        assert !find(blank.scan(turn,eye),"右",Gate.COR).pass();
        cfg.set(Gate.PENALTY,5);
        assert !find(scan.scan(turn,eye),"右",Gate.COR).pass();
    }

    private static void checkCrossing() {
        var cfg = new SightSettings();
        var source = new Room(1,"Corridor","COR","south",1,0,0,0,5,5,7,false);
        var crossing = new Room(2,"Square","SQU","south",2,-3,0,7,11,7,11,false);
        var entry = new Door(1,2,2,1,7,0,1,false,false);
        var side = new Door(2,0,8,1,12,1,0,false,false);
        var plan = new FloorPlan(Map.of(1L,source,2L,crossing),List.of(entry));
        var model = new SightScan(plan,List.of(side),cfg,d -> Panel.OPEN);
        var eye = new Point(1.5,2.62,4.9);
        cfg.set(Gate.COR_SIDE,1);
        var rows = model.scan(source,eye);
        assert find(rows,"前",Gate.SQU).pass();
        assert rows.stream().noneMatch(r -> r.parent()==2 && r.slot().index()!=0 && r.gate()==Gate.EXIT);
        assert find(rows,"前›左",Gate.DOOR).pass();
        assert !find(rows,"前›左",Gate.NONE).pass();
        // A known crossing does not imply the door or the room behind either fixed opening.
        cfg.set(Gate.EXIT,2);
        var blocked = model.scan(source,eye);
        assert find(blocked,"前",Gate.SQU).pass();
        assert blocked.stream().noneMatch(r -> r.path().equals("前›左"));
        cfg.set(Gate.EXIT,768);
        cfg.set(Gate.SQU,1);
        var unknown = model.scan(source,eye);
        assert !find(unknown,"前",Gate.SQU).pass();
        assert unknown.stream().noneMatch(r -> r.parent()==2 && r.slot().index()!=0);
        assert find(unknown,"前›前",Gate.EXIT).pass();
    }

    private static void checkRoomDeck(Path file) throws Exception {
        var eyes = new java.util.HashSet<Point>();
        var names = new java.util.HashSet<String>();
        var angles = new java.util.EnumMap<Gate,java.util.List<Double>>(Gate.class);
        SightSettings cfg = new SightSettings();
        cfg.set(Gate.EXIT,512);
        for (String line : Files.readAllLines(file)) {
            var trial = SightDeck.Trial.parse(line);
            String[] f = trial.fields();
            assert names.add(f[0]) && !f[6].isEmpty() : line;
            Point eye = new Point(Double.parseDouble(f[1]), Double.parseDouble(f[2]), Double.parseDouble(f[3]));
            assert eyes.add(eye) : "Duplicate viewpoint " + line;
            near(eye.x()-Math.floor(eye.x()),.5);
            near(eye.z()-Math.floor(eye.z()),.5);
            assert Math.abs(Double.parseDouble(f[4])) <= 180 && Math.abs(Double.parseDouble(f[5])) <= 90;
            angles.computeIfAbsent(trial.gate(), k -> new java.util.ArrayList<>()).add(trial.msr());
        }
        for (Gate g : Gate.values()) {
            if (g == Gate.DOOR || g == Gate.PENALTY || g == Gate.WIDTH || g == Gate.DEAD_END) continue;
            var values = angles.get(g);
            assert values != null && values.size() >= 3 : g;
            double low = java.util.Collections.min(values), high = java.util.Collections.max(values);
            assert high/low >= 4 : "Too narrow to search: " + g;
            double initial = 1000/cfg.value(g);
            assert low < initial && high > initial : "Missing a side of " + g;
        }
    }

    private static void checkRepeatedViews(Path file, Path labels) throws Exception {
        var seen = new java.util.HashSet<String>();
        for (String line : Files.readAllLines(file.resolveSibling("balanced.txt"))) {
            var f = SightDeck.Trial.parse(line).fields();
            seen.add(f[1]+" "+f[2]+" "+f[3]);
        }
        var lines = Files.readAllLines(file);
        assert lines.size() == 4*16;
        for (int start=0; start<lines.size(); start+=16) {
            var counts = new java.util.EnumMap<Gate,Integer>(Gate.class);
            for (String line : lines.subList(start,start+16)) {
                var t = SightDeck.Trial.parse(line);
                String[] f = t.fields();
                assert seen.add(f[1]+" "+f[2]+" "+f[3]) : line;
                assert !f[6].isBlank() && f[0].startsWith("r3-") : line;
                near(Double.parseDouble(f[1])-Math.floor(Double.parseDouble(f[1])),.5);
                near(Double.parseDouble(f[3])-Math.floor(Double.parseDouble(f[3])),.5);
                if (t.gate()==Gate.EXIT) assert !f[6].endsWith("前") : line;
                counts.merge(t.gate(),1,Integer::sum);
            }
            assert counts.size()==14 && counts.get(Gate.EXIT)==3;
        }
        Files.writeString(labels,"{}\n");
        assert SightDeck.resumeIndex(lines,labels)==0;
        var test = List.of("r3-1 1.5 5.62 3.5 90 0 前 LIB 1.5",
                "r3-2 2.5 5.62 3.5 90 0 前 LIB 1.5","r3-3 3.5 5.62 3.5 90 0 前 LIB 1.5");
        String record = """
            {"scene":"r3-2","gate":"LIB","path":"前","eyeX":2.5,"eyeY":5.62,"eyeZ":3.5,"effective_sr":0.0015,"visible":false}
            """;
        String last = record.replace("r3-2","r3-3").replace("2.5","3.5");
        Files.writeString(labels,record+record.replace("r3-2","r3-1").replace("2.5","1.5")
                +last.replace("0.0015","0.003")+last.replace("LIB","STA")+last.replace("3.5","4.5"));
        assert SightDeck.resumeIndex(test,labels)==2;
        Files.writeString(labels,record+last);
        assert SightDeck.resumeIndex(test,labels)==0;
    }

    private static void checkFollowUps(Path labels) throws Exception {
        var lines = new java.util.ArrayList<String>();
        for (int v : new int[]{1,4,8,16,32,64,256})
            lines.add("t"+v+" "+v+".5 20.62 3.5 90 0 前 PRI "+v);
        lines.add("other 10.5 10.62 3.5 90 0 左 LIB 0.24");
        var cfg = new SightSettings();
        String record = "{\"scene\":\"t16\",\"gate\":\"PRI\",\"path\":\"前\",\"eyeX\":16.5,\"eyeY\":20.62,"
                + "\"eyeZ\":3.5,\"effective_sr\":0.016,\"visible\":true}\n";
        Files.writeString(labels,record);
        var skipped = new SightDeck(lines,cfg,labels);
        for (String wrong : List.of(record.replace("t16","t4"),record.replace("PRI","EXIT"),
                record.replace("前","左"),record.replace("16.5","16.6"),record.replace("0.016","0.006")))
            Files.writeString(labels,wrong,java.nio.file.StandardOpenOption.APPEND);
        skipped.readAnswers();
        skipped.next();
        assert skipped.current().gate()==Gate.LIB;
        var deck = new SightDeck(lines,cfg,labels);
        near(deck.current().msr(),16);
        Files.writeString(labels,record,java.nio.file.StandardOpenOption.APPEND);
        deck.readAnswers();
        deck.next(); near(deck.current().msr(),4);
        deck.answer(false); deck.next(); near(deck.current().msr(),8);
        deck.previous(); near(deck.current().msr(),4);
        deck.answer(true); deck.next(); near(deck.current().msr(),1);
        deck.answer(true); deck.next();
        assert deck.current().gate()==Gate.LIB && deck.progress().contains("最小");
        deck = new SightDeck(lines,cfg,labels);
        deck.answer(false); deck.next(); near(deck.current().msr(),64);
        deck.answer(false); deck.next(); near(deck.current().msr(),256);
        deck.answer(false); deck.next();
        assert deck.current().gate()==Gate.LIB && deck.progress().contains("最大");
        cfg.set(Gate.PRI,125);
        near(new SightDeck(lines,cfg,labels).current().msr(),8);
        var exits = List.of("a 16.5 20.62 3.5 90 0 左 EXIT 1.3",
                "b 16.5 20.62 3.5 90 0 前›左 COR_SIDE 1",
                "c 16.5 20.62 3.5 90 0 前›左 COR_SIDE 1.3");
        var separate = new SightDeck(exits,cfg,labels);
        separate.next();
        assert separate.current().gate()==Gate.COR_SIDE;
        near(separate.current().msr(),1);
        String side = record.replace("t16","b").replace("前","前›左").replace("0.016","0.001")
                .replace("\"PRI\"","\"EXIT\",\"threshold_gate\":\"COR_SIDE\"");
        Files.writeString(labels,side,java.nio.file.StandardOpenOption.APPEND);
        separate.readAnswers();
        separate.next();
        assert separate.progress().contains("最小");
    }

    public static void main(String[] args) throws Exception {
        checkFollowUps(Path.of(args[0],"labels.jsonl"));
        checkRoomDeck(Path.of(args[1]).resolveSibling("balanced.txt"));
        checkRepeatedViews(Path.of(args[1]).resolveSibling("repeat.txt"), Path.of(args[0],"repeat.jsonl"));
        checkWallAndFrames();
        checkCrossing();
        checkWindowEvidence();
        checkPresets(Path.of(args[1]));
        var cone = new SightCone(new Point(0,0,0));
        for (int x : new int[]{-1,1}) {
            Face f = new Face(new Point(1.5*x,0,0),x,0);
            near(cone.through(f).sr, 2*Math.PI/3);
            near(cone.through(f).through(f).sr, 2*Math.PI/3);
            near(cone.through(f).through(new Face(new Point(-x,0,0),-x,0)).sr, 0);
            near(cone.through(f).through(new Face(new Point(1.5*x,0,3),x,0)).sr, 0);
            assert cone.through(f).through(f.advance(1)).sr < cone.through(f).sr;
        }
        SightSettings cfg = new SightSettings();
        var narrow = new SightCone(new Point(0,0,0));
        var face = new Face(new Point(0,0,100),0,1);
        var sliver = narrow.through(face,-.25,.25,-12,12);
        var trimmed = sliver.through(face,-.25,.25,-3,3);
        assert trimmed.shortAngle() <= sliver.shortAngle()+1e-14;
        assert sliver.shortAngle() < 1./160 && sliver.sr > 1./4096;
        assert cfg.set(Gate.WIDTH,0) && !cfg.set(Gate.WIDTH,.5) && cfg.set(Gate.WIDTH,160);
        assert !cfg.set(Gate.EXIT,Double.NaN) && !cfg.set(Gate.PENALTY,.5) && !cfg.set(Gate.SQU,0);
        assert cfg.value(Gate.EXIT)==768 && cfg.value(Gate.COR_SIDE)==1000;
        assert cfg.value(Gate.COR)==192 && cfg.value(Gate.SQU)==640 && cfg.value(Gate.FIV)==1024;
        Room jail = new Room(1,"PrisonHall","PRI","east",2,153618,20,-542717,11,5,9,false);
        Room cor = new Room(2,"Corridor","COR","east",3,153629,20,-542717,7,5,5,false);
        Door entry = new Door(1,2,153629,21,-542715,1,0,false,false);
        Door right = new Door(2,0,153632,21,-542712,0,1,false,false);
        Door front = new Door(2,3,153636,21,-542715,1,0,true,false);
        var left = new Room(3,"LeftTurn","LEF","east",4,153636,20,-542717,5,5,5,false);
        var plan = new FloorPlan(Map.of(1L,jail,2L,cor,3L,left),List.of(entry,front));
        for (boolean yes : new boolean[]{true,false}) {
            var model = new SightScan(plan,yes ? List.of(right) : List.of(),cfg,
                    d -> d.narrow() ? Panel.WINDOW : Panel.OPEN);
            Point eye = model.eye(jail,View.ENTER,null);
            near(eye.x(),153619.5); near(eye.z(),-542714.5); near(eye.y(),22.62);
            near(model.eye(cor,View.PEEK,null).x(),153629.5);
            for (int b : new int[]{144,256,384,4096}) {
                cfg.set(Gate.EXIT,b);
                assert cfg.value(Gate.COR)==192 && cfg.value(Gate.SQU)==640 && cfg.value(Gate.FIV)==Math.max(1024,b);
                cfg.set(Gate.COR_SIDE,1000);
                var regular = model.scan(jail,eye);
                assert find(regular,"前›右",Gate.EXIT).pass();
                assert find(regular,"前›前",Gate.EXIT).thresholdGate()==Gate.EXIT;
                assert find(regular,"前",Gate.COR).evidence()==null;
                cfg.set(Gate.COR_SIDE,b);
                var rows = model.scan(jail,eye);
                Row side = find(rows,"前›右",Gate.EXIT);
                near(side.effective(),.006140188501687849);
                assert side.thresholdGate()==Gate.COR_SIDE;
                assert side.pass() == (b!=144);
                assert side.result().equals(b==144?"未知":yes?"有口":"无口");
                assert !side.pass() || find(rows,"前",Gate.COR).pass();
                assert rows.stream().noneMatch(r->r.path().equals("前›右") && r.gate()==Gate.DOOR);
                var through = find(rows,"前›前",Gate.LEF);
                near(through.raw()/through.effective(),2.5);
                var opened = new SightScan(plan,List.of(),cfg,d -> Panel.OPEN);
                assert find(opened.scan(jail,eye),"前›前",Gate.LEF).effective() > through.effective();
            }
            // Force an ambiguous interior. Only a visible cut in the wall can reveal the type.
            cfg.set(Gate.COR,1);
            cfg.set(Gate.COR_SIDE,1000);
            var uncertain = model.scan(jail,eye);
            Row type = find(uncertain,"前",Gate.COR);
            assert type.effective()<1 && type.pass()==yes;
            assert find(uncertain,"前›前",Gate.EXIT).pass();
            if (yes) {
                // The second side is a failed generation attempt. It also unlocks the first side.
                assert type.evidence().side().equals("右");
                near(type.evidence().effective(),.006140188501687849);
                assert find(uncertain,"前›左",Gate.EXIT).result().equals("无口");
                assert find(uncertain,"前›右",Gate.EXIT).result().equals("有口");
            } else {
                assert type.evidence()==null;
                assert uncertain.stream().noneMatch(r -> r.parent()==2 && r.slot().index()!=0);
            }
            cfg.set(Gate.COR_SIDE,144);
            var hidden = model.scan(jail,eye);
            assert !find(hidden,"前",Gate.COR).pass();
            assert hidden.stream().noneMatch(r -> r.parent()==2 && r.slot().index()!=0);
            cfg.reset();
        }
        for (String facing : List.of("west","north","east","south")) {
            boolean x = facing.equals("east") || facing.equals("west");
            Room five = new Room(9,"FiveWayCrossing","FIV",facing,1,0,0,0,x?11:10,9,x?10:11,false);
            var slots = SightScan.frames(five,List.of());
            boolean mirrored = facing.equals("west") || facing.equals("north");
            for (int i=1;i<5;i++) {
                Slot s = slots.get(i);
                assert s.exitGate()==Gate.EXIT;
                int control = mirrored ? (i%2==1?i+1:i-1) : i;
                assert s.index()==i && s.control()==control;
                near(s.near().center().y(),control%2==1?4.5:6.5);
                near(x?s.near().center().x():s.near().center().z(),i%2==1?2.5:8.5);
            }
        }
        Path config = Path.of(args[0],"settings.properties");
        cfg.set(Gate.EXIT,4096);
        cfg.set(Gate.COR_SIDE,899);
        cfg.save(config);
        SightSettings copy = new SightSettings();
        copy.load(config);
        assert copy.value(Gate.EXIT)==4096 && copy.value(Gate.COR)==192 && copy.value(Gate.SQU)==640;
        assert copy.value(Gate.COR_SIDE)==899 && copy.value(Gate.FIV)==4096;
        Files.writeString(config,"EXIT=0\n");
        try { copy.load(config); throw new AssertionError(); } catch (IllegalArgumentException expected) {}
        assert copy.value(Gate.EXIT)==4096;
        System.out.println("Sight calibration geometry, side evidence, thresholds, windows and five-way frames passed");
    }
}

package io.github.mjtb49.strongholdtrainer.map;

import java.util.*;
import static io.github.mjtb49.strongholdtrainer.eyeinside.EyeInsideSession.Disclosure.*;
import static io.github.mjtb49.strongholdtrainer.map.FloorPlan.*;

public final class FloorPlanSmoke {
    private static void check(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static Room room(long id, String code, int x, int y) {
        return new Room(id, code, code, "east", 1, x, y, 0, 10, 6, 8, false);
    }

    public static void main(String[] args) {
        Room start = room(42, "SPI*", 0, 20);
        Room crossing = room(10, "FIV", 10, 20);
        Room secret = room(11, "LIB", 20, 30);
        Room portal = room(12, "POR", 0, 30);
        Door forward = new Door(42, 10, 10, 21, 3, 1, 0, false, false);
        Door hidden = new Door(10, 11, 20, 24, 3, 1, 0, true, true);
        Door target = new Door(10, 12, 9, 31, 3, -1, 0, false, false);
        var doors = List.of(forward, hidden, target);
        var plan = new FloorPlan(Map.of(42L,start,10L,crossing,11L,secret,12L,portal), doors);
        var absent = new FloorPlan(Map.of(42L,start,10L,crossing,12L,portal), doors);
        var entered = Set.of(42L, 10L);
        var view = Map.of(42L, VISITED, 10L, VISITED, 11L, HIDDEN);
        var a = plan.project(Mode.EXPLORATION, 10, entered, view, false);
        var b = absent.project(Mode.EXPLORATION, 10, entered, view, false);
        check(a.equals(b) && a.maxX() == 25 && a.maxY() == 27, "Hidden child changed geometry");
        check(a.doors().size() == 2 && a.doors().get(1).frontier(), "Hidden frontier lost");
        var fog = plan.project(Mode.FOG, 42, entered, view, false);
        check(fog.rooms().size() == 2 && fog.doors().size() == 1, "Fog leaked other branches");
        var full = plan.project(Mode.FULL, 10, entered, view, false);
        check(full.rooms().size() == 4 && full.maxX() == 30, "Full map cropped");
        check(full.opacity(start, 25, false) == .1 && full.opacity(portal, 25, false) > .1,
                "Tie must favor upper level");
        check(full.opacity(portal, 21, true) == 0 && full.opacity(start, 21, true) == 1, "Slice");
        check(plan.correct(target, 10) && plan.correct(hidden, 11) && !plan.correct(hidden, 10), "Route");
        var inferred = plan.project(Mode.EXPLORATION, 11, Set.of(42L,11L),
                Map.of(42L,VISITED,10L,VISITED,11L,VISITED), false);
        check(inferred.rooms().stream().filter(Visible::inferred).map(Visible::room).toList()
                .equals(List.of(crossing)), "Wormhole traversal marked as physical");
        var nativeView = plan.project(Mode.EXPLORATION, 10, entered, Map.of(), true);
        check(nativeView.rooms().size() == 2 && nativeView.doors().size() == 3, "Native threshold hints");
        var narrow = plan.project(Mode.EXPLORATION, 42, Set.of(42L),
                Map.of(42L,VISITED,10L,OBSCURED), false);
        check(narrow.maxX() == 15 && narrow.rooms().stream().noneMatch(v -> v.room().code().equals("FIV")),
                "Narrow door leaked room bounds or type");
        check(nativeView.rooms().stream().allMatch(Visible::showStairs), "Native missed entered stairs");
        check(a.rooms().stream().noneMatch(v -> v.room().id() == 11 && v.showStairs()), "Hidden wall marked");
        testElevationDisclosure();
        testRoomSymbols();
        System.out.println("Floor plan visibility, elevation disclosure, traversal and route passed");
    }
    private static void testElevationDisclosure() {
        Room here = room(42, "FIV", 0, 20);
        Door door = new Door(42, 10, 10, 25, 3, 1, 0, true, false);
        Room stairs = room(10, "STA", 10, 18);
        var plan = new FloorPlan(Map.of(42L, here, 10L, stairs), List.of(door));
        var otherFloor = new FloorPlan(Map.of(42L, here, 10L, room(10, "STA", 10, 24)), List.of(door));
        var corridor = new FloorPlan(Map.of(42L, here, 10L, room(10, "COR", 10, 24)), List.of(door));
        for (Mode mode : List.of(Mode.EXPLORATION, Mode.FOG)) {
            for (var state : List.of(HIDDEN, OBSCURED, KNOWN, LIBRARY)) {
                var view = Map.of(42L, VISITED, 10L, state);
                var a = plan.project(mode, 42, Set.of(42L), view, false);
                var b = otherFloor.project(mode, 42, Set.of(42L), view, false);
                check(a.equals(b), "Frontier height affected bounds, opacity or slice: " + state);
                check(a.rooms().stream().noneMatch(v -> v.room().id() == 10 && v.showStairs()), "Unvisited stairs marked: " + state);
                if (state == HIDDEN || state == OBSCURED) {
                    check(a.equals(corridor.project(mode, 42, Set.of(42L), view, false)),
                            "Masked stairs distinguishable from corridor");
                }
            }
            var visited = plan.project(mode, 10, Set.of(42L, 10L), Map.of(42L, VISITED, 10L, VISITED), false);
            check(visited.rooms().stream().filter(Visible::showStairs).count() == 2, "Missing crossing or stairs");
            check(visited.doors().equals(otherFloor.project(mode, 10, Set.of(42L, 10L),
                    Map.of(42L, VISITED, 10L, VISITED), false).doors()), "Unexpected door change");
        }
        var full = plan.project(Mode.FULL, 42, Set.of(42L), Map.of(42L, VISITED, 10L, OBSCURED), false);
        check(full.rooms().stream().filter(Visible::showStairs).count() == 2, "Full missed stairs");
        var unseen = plan.project(Mode.EXPLORATION, 42, Set.of(42L), Map.of(), true);
        check(unseen.rooms().size() == 1 && unseen.rooms().get(0).showStairs(), "Native exposure");
    }

    private record Rect(double x, double z, double w, double d, int color) {}

    private static void testRoomSymbols() {
        for (String code : List.of("FIV", "STA", "SPI", "SPI*")) {
            boolean five = code.equals("FIV");
            int width = five ? 10 : 5, depth = five ? 11 : code.equals("STA") ? 8 : 5;
            for (String facing : List.of("north", "south", "east", "west")) {
                boolean swap = facing.equals("west") || facing.equals("east");
                Room r = new Room(10, code, code, facing, 1, -14, 18, 27,
                        swap ? depth : width, 11, swap ? width : depth, false);
                for (var state : List.of(KNOWN, HIDDEN, OBSCURED, LIBRARY))
                    check(!new Visible(r, state, false, true).showStairs(), "Premature marker " + code);
                check(new Visible(r, VISITED, false, true).showStairs(), "Missing " + code);
                for (double scale : new double[]{1.5, 4, 10}) {
                    List<Rect> marks = new ArrayList<>();
                    new RoomSymbols(r, (x, z, w, d, color) -> {
                        x -= r.x();
                        z -= r.z();
                        check(x >= .999 && z >= .999 && x + w <= r.w() - .999 && z + d <= r.d() - .999,
                                "Marker on wall or door " + code + " " + facing);
                        if (facing.equals("north")) z = r.d() - z - d;
                        if (facing.equals("west")) x = r.w() - x - w;
                        marks.add(swap ? new Rect(z, x, d, w, color) : new Rect(x, z, w, d, color));
                    }).stairs(scale);
                    if (five) {
                        var up = marks.stream().filter(m -> m.color == RoomSymbols.HIGH).toList();
                        var down = marks.stream().filter(m -> m.color == RoomSymbols.LOW).toList();
                        checkFlight(up, 2.5, true);
                        checkFlight(down, 6.5, false);
                        check(up.size() == down.size() && down.stream().allMatch(m -> m.z > 4 && m.z + m.d < 7),
                                "Descent must be visible before bridge");
                        check(marks.stream().filter(m -> m.z > 7 && m.z + m.d < 10 && m.w < .4).count() >= 6,
                                "Missing dashed underpass");
                    } else {
                        checkFlight(marks, 2.5, false);
                        check(marks.get(0).color == RoomSymbols.HIGH &&
                                marks.get(marks.size() - 1).color == RoomSymbols.LOW, "Inverted stairs");
                    }
                }
            }
        }
    }

    private static void checkFlight(List<Rect> treads, double center, boolean rising) {
        check(treads.size() >= 2, "Unreadable flight");
        Rect previous = null;
        for (Rect tread : treads) {
            check(Math.abs(tread.x + tread.w / 2 - center) < .0001, "Treads left their lane");
            if (previous != null) {
                check(previous.z + previous.d < tread.z, "Overlapping treads");
                check(rising ? previous.w < tread.w : previous.w > tread.w, "Wrong taper");
            }
            previous = tread;
        }
    }
}

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import io.github.mjtb49.strongholdtrainer.eyeinside.EyeInsideConfig;
import io.github.mjtb49.strongholdtrainer.eyeinside.RuntimeInstaller;

import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;

/** Run with the platform JAR and Gson on the class path. Use a fresh, disposable game directory. */
public final class InstallerSmoke {
    private static void check(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static JsonObject read(Path path) throws IOException {
        return new JsonParser().parse(Files.readString(path)).getAsJsonObject();
    }

    private static void reject(Path game, JsonObject manifest, Path zip, String message) throws IOException {
        Path file = Files.writeString(game.resolve("bad-manifest.json"), manifest.toString());
        try {
            RuntimeInstaller.install(game, true, ignored -> {}, file, zip);
            throw new AssertionError("Accepted a bad package: " + message);
        } catch (IOException expected) {
            check(expected.getMessage().contains(message), expected.toString());
        }
    }

    private static void interruptedUpdate(Path root) throws IOException {
        // Stop midway through two swaps. The new runtime is live and the previous cores
        // have been moved aside, but the new cores have not been switched in yet.
        Path work = Files.createDirectory(root.resolve(".runtime-install"));
        Files.createFile(work.resolve(".eye-inside-staging"));
        Path stage = Files.createDirectory(work.resolve("new"));
        Path old = Files.createDirectory(work.resolve("previous"));
        Files.createDirectory(stage.resolve("bundled-cores"));
        Files.createFile(stage.resolve("config.json"));
        Files.createFile(stage.resolve("install-manifest.json"));
        Files.createFile(work.resolve("switching"));
        Files.move(root.resolve("runtime"), old.resolve("runtime"));
        Files.createDirectory(root.resolve("runtime"));
        Files.move(root.resolve("bundled-cores"), old.resolve("bundled-cores"));
    }

    public static void main(String[] args) throws Exception {
        check(RuntimeInstaller.hasBundle(), "Missing packaged installer resources");
        Path game = Files.createDirectories(Path.of(URI.create(args[0])));
        Path root = Files.createDirectory(game.resolve(".eye_inside_next"));
        Path custom = Files.createDirectories(root.resolve("cores")).resolve("user.txt");
        Path log = Files.createDirectories(root.resolve("logs")).resolve("user.log");
        Path legacy = Files.createDirectories(game.resolve(".eye_inside")).resolve("config.json");
        Files.writeString(custom, "user core");
        Files.writeString(log, "user log");
        Files.writeString(legacy, "legacy");
        Path config = root.resolve("config.json");
        Files.writeString(config, "{\"pythonExecutable\":\"old\",\"custom\":{\"value\":42}}");

        RuntimeInstaller.install(game, false, System.out::println);
        Path receipt = root.resolve("install-manifest.json");
        JsonObject manifest = read(receipt);
        EyeInsideConfig installed = EyeInsideConfig.load(root);
        Path server = installed.backendEntry;
        String source = Files.readString(server);
        check(Files.isExecutable(installed.pythonExecutable), "Interpreter is not executable");
        check(installed.pythonExecutable.startsWith(root.resolve("runtime/python")), "External Python");
        check(manifest.get("python").equals(read(config).get("pythonExecutable")), "Python is not relative");
        check(manifest.get("entry").equals(read(config).get("backendEntry")), "Server is not relative");
        Path core = root.resolve("bundled-cores/baseline/manifest.json");
        String baseline = Files.readString(core);

        FileTime old = FileTime.fromMillis(1_600_000_000_000L);
        Files.setLastModifiedTime(server, old);
        RuntimeInstaller.install(game, false, System.out::println);
        check(Files.getLastModifiedTime(server).equals(old), "Reinstalled an intact runtime");
        interruptedUpdate(root);
        RuntimeInstaller.install(game, false, System.out::println);
        check(Files.getLastModifiedTime(server).equals(old) && Files.readString(core).equals(baseline),
                "Interrupted switch was not rolled back");

        Files.writeString(server, "damaged");
        Files.delete(core);
        RuntimeInstaller.install(game, false, System.out::println);
        check(Files.readString(server).equals(source) && Files.readString(core).equals(baseline), "Repair failed");
        Files.setLastModifiedTime(server, old);
        RuntimeInstaller.install(game, true, System.out::println);
        check(!Files.getLastModifiedTime(server).equals(old), "Forced installation did not run");

        Path zip = game.resolve("payload.zip");
        try (InputStream payload = RuntimeInstaller.class.getResourceAsStream("/eye-inside-install/payload.zip")) {
            Files.copy(payload, zip);
        }
        // Replacing the mod with a newer or older release must replace the
        // installation receipt even if both versions use the same payload.
        JsonObject next = read(receipt);
        next.addProperty("version", "99.0.0-rc.1");
        Path nextFile = Files.writeString(game.resolve("candidate.json"), next.toString());
        RuntimeInstaller.install(game, false, System.out::println, nextFile, zip);
        check(read(receipt).get("version").equals(next.get("version")), "Upgrade failed");
        RuntimeInstaller.install(game, false, System.out::println);
        check(read(receipt).get("version").equals(manifest.get("version")), "Downgrade failed");

        JsonObject wrongPlatform = read(receipt);
        wrongPlatform.addProperty("platform", "unsupported");
        reject(game, wrongPlatform, zip, "This Java runtime");
        JsonObject traversal = read(receipt);
        traversal.getAsJsonObject("files").addProperty("runtime/python/../../cores/user.txt", "0".repeat(64));
        reject(game, traversal, zip, "Unsafe installation path");
        JsonObject corrupt = read(receipt);
        corrupt.getAsJsonObject("files").addProperty("runtime/backend/server.py", "0".repeat(64));
        reject(game, corrupt, zip, "SHA-256 mismatch for runtime/backend/server.py");
        manifest.addProperty("sha256", "0".repeat(64));
        reject(game, manifest, zip, "SHA-256 mismatch for payload.zip");
        Files.delete(zip);

        check(Files.readString(server).equals(source), "Rejected package changed the live server");
        check(Files.readString(core).equals(baseline), "Rejected package changed a core");
        check(!Files.exists(root.resolve(".runtime-install")), "Staging data left behind");
        check(read(config).getAsJsonObject("custom").get("value").getAsInt() == 42, "Lost user config");
        check(Files.readString(custom).equals("user core") && Files.readString(log).equals("user log")
                && Files.readString(legacy).equals("legacy"), "Changed user files or legacy installation");
        String broken = "{\"incomplete\":";
        Files.writeString(config, broken);
        RuntimeInstaller.install(game, false, System.out::println);
        EyeInsideConfig.load(root);
        try (var backups = Files.newDirectoryStream(root, "backup-*")) {
            Path saved = backups.iterator().next().resolve("config.json");
            check(Files.readString(saved).equals(broken), "Lost damaged user settings");
        }
        System.out.println("Offline installation, verification, rollback and repair passed");
    }
}

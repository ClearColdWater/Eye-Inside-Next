import io.github.mjtb49.strongholdtrainer.ml.NativeCache;
import org.tensorflow.SavedModelBundle;

import java.nio.file.Files;
import java.nio.file.Path;

/** The installer and Python smoke tests never initialize the other, TensorFlow pipeline. */
public class NativeModelsSmoke {
    public static void main(String[] models) throws Exception {
        String property = "org.bytedeco.javacpp.cachedir";
        Path game = Path.of(".").toAbsolutePath().normalize();
        System.setProperty(property, "custom-cache");
        if (NativeCache.select(game, 0) != null || !"custom-cache".equals(System.getProperty(property)))
            throw new AssertionError("Ignored an explicit JavaCPP cache");
        System.clearProperty(property);
        if (NativeCache.select(game, Long.MAX_VALUE) != null) throw new AssertionError("Changed healthy cache");
        Path cache = NativeCache.select(game, 0);
        if (cache == null || !cache.startsWith(game)) throw new AssertionError("Missing low-space fallback");
        try {
            if (models.length != 6) throw new AssertionError("Expected six models");
            for (String model : models) {
                try (var bundle = SavedModelBundle.load(model)) {
                    if (!bundle.metaGraphDef().containsSignatureDef("serving_default"))
                        throw new AssertionError("Missing model signature in " + model);
                }
            }
            try (var paths = Files.walk(cache)) {
                if (paths.noneMatch(p -> p.endsWith("jnitensorflow.dll")))
                    throw new AssertionError("Native DLL was not extracted into the game cache");
            }
        } finally {
            NativeCache.restore(cache);
        }
        if (System.getProperty(property) != null) throw new AssertionError("Leaked cache property");
        System.out.println("Loaded all six Windows Native models using the low-space fallback.");
    }
}

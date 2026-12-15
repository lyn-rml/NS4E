package fr.ensta.ns4e.simulator;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** Reading .env: comments, quotes, the search in parent folders, and env overrides. */
class SettingsTest {

    @TempDir
    Path repo; // JUnit creates and deletes this folder

    private void writeEnv(String content) throws IOException {
        Files.writeString(repo.resolve(".env"), content);
    }

    @Test
    void readsDotEnvFromAParentFolder() throws IOException {
        writeEnv("""
                # comment
                NS4E_SIMULATOR_API_KEY="abc"
                MQTT_SIMULATOR_USER=ns4e-simulator
                MQTT_SIMULATOR_PASSWORD='p=w'
                MQTT_PORT=1883
                """);
        Path simulatorDir = Files.createDirectory(repo.resolve("simulator"));

        Settings settings = Settings.load(Map.of(), simulatorDir);

        assertEquals("abc", settings.serviceKey());
        assertEquals("p=w", settings.mqttPassword()); // "=" inside a value is kept
        assertEquals(Settings.DEFAULT_API_URL, settings.apiBaseUrl().toString());
        assertFalse(settings.toString().contains("p=w")); // secrets never printed
    }

    @Test
    void environmentWinsOverTheFile() throws IOException {
        writeEnv("NS4E_SIMULATOR_API_KEY=file\nMQTT_SIMULATOR_USER=u\nMQTT_SIMULATOR_PASSWORD=p\n");
        Settings settings = Settings.load(Map.of("NS4E_SIMULATOR_API_KEY", "env"), repo);
        assertEquals("env", settings.serviceKey());
    }

    @Test
    void missingKeyIsAClearError() throws IOException {
        writeEnv("MQTT_SIMULATOR_USER=u\n");
        IllegalStateException error = assertThrows(IllegalStateException.class, () -> Settings.load(Map.of(), repo));
        assertEquals("NS4E_SIMULATOR_API_KEY manque dans .env (voir .env.example).", error.getMessage());
    }
}

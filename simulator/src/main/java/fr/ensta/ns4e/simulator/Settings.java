package fr.ensta.ns4e.simulator;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;

/**
 * Settings of the simulator, read from the project's {@code .env} file and the environment.
 *
 * <p>The same {@code .env} as the backend and psql is used, so every secret lives in one
 * place. A real environment variable wins over the file (handy to test another value).
 *
 * @param apiBaseUrl   base URL of the API, e.g. http://localhost:8000/api/v1
 * @param serviceKey   NS4E_SIMULATOR_API_KEY, sent as X-NS4E-Service-Key
 * @param mqttHost     broker host (MQTT_HOST)
 * @param mqttPort     broker port (MQTT_PORT)
 * @param mqttUser     MQTT account of the simulator (MQTT_SIMULATOR_USER)
 * @param mqttPassword its password (MQTT_SIMULATOR_PASSWORD)
 */
public record Settings(
        URI apiBaseUrl,
        String serviceKey,
        String mqttHost,
        int mqttPort,
        String mqttUser,
        String mqttPassword) {

    static final String DEFAULT_API_URL = "http://localhost:8000/api/v1";

    /** How many folders up from the working directory to look for .env (simulator/ -> repo root). */
    private static final int DOTENV_SEARCH_DEPTH = 3;

    /**
     * Load the settings.
     *
     * @param environment the process environment (System.getenv() in production, a map in tests)
     * @param startDir    folder where the search for .env starts
     * @return the settings
     * @throws IllegalStateException if a required key is missing
     */
    public static Settings load(Map<String, String> environment, Path startDir) {
        Map<String, String> values = new HashMap<>();
        findDotEnv(startDir).ifPresent(file -> values.putAll(readDotEnv(file)));
        values.putAll(environment); // the real environment wins over the file

        return new Settings(
                URI.create(values.getOrDefault("NS4E_API_URL", DEFAULT_API_URL)),
                required(values, "NS4E_SIMULATOR_API_KEY"),
                values.getOrDefault("MQTT_HOST", "localhost"),
                Integer.parseInt(values.getOrDefault("MQTT_PORT", "1883")),
                required(values, "MQTT_SIMULATOR_USER"),
                required(values, "MQTT_SIMULATOR_PASSWORD"));
    }

    /** Look for .env in startDir, then in its parents. */
    static Optional<Path> findDotEnv(Path startDir) {
        Path dir = startDir.toAbsolutePath();
        for (int level = 0; level <= DOTENV_SEARCH_DEPTH && dir != null; level++) {
            Path candidate = dir.resolve(".env");
            if (Files.isRegularFile(candidate)) {
                return Optional.of(candidate);
            }
            dir = dir.getParent();
        }
        return Optional.empty();
    }

    /**
     * Parse a .env file: KEY=VALUE lines; blank lines and # comments are skipped;
     * surrounding quotes are removed.
     */
    static Map<String, String> readDotEnv(Path file) {
        Map<String, String> values = new HashMap<>();
        try {
            for (String rawLine : Files.readAllLines(file)) {
                String line = rawLine.strip();
                int equals = line.indexOf('=');
                if (line.isEmpty() || line.startsWith("#") || equals <= 0) {
                    continue;
                }
                String key = line.substring(0, equals).strip();
                String value = line.substring(equals + 1).strip();
                if (value.length() >= 2 && (value.startsWith("\"") && value.endsWith("\"")
                        || value.startsWith("'") && value.endsWith("'"))) {
                    value = value.substring(1, value.length() - 1);
                }
                values.put(key, value);
            }
        } catch (IOException error) {
            throw new UncheckedIOException("Lecture impossible de " + file, error);
        }
        return values;
    }

    private static String required(Map<String, String> values, String key) {
        String value = values.get(key);
        if (value == null || value.isBlank()) {
            throw new IllegalStateException(key + " manque dans .env (voir .env.example).");
        }
        return value;
    }

    /** Never print the secrets: a record's default toString would show every field. */
    @Override
    public String toString() {
        return "Settings[api=" + apiBaseUrl + ", mqtt=" + mqttUser + "@" + mqttHost + ":" + mqttPort + "]";
    }
}

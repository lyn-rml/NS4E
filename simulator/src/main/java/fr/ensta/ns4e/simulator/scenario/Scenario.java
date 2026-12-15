package fr.ensta.ns4e.simulator.scenario;

import fr.ensta.ns4e.simulator.Json;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.format.DateTimeParseException;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * What happens during a run, written as data (a JSON file), not as code:
 *
 * <pre>
 * { "initial": {"Pompe 1": "ON", "Pompe 2": "ON", "Pompe 3": "OFF"},
 *   "events":  [ {"at": "PT4M", "equipment": "Pompe 3", "command": "ON"} ] }
 * </pre>
 * Machines are named, never given by id: ids change when the database is rebuilt.
 * "at" is an ISO 8601 duration from the start: PT4M = 4 minutes, PT30S = 30 seconds.
 *
 * @param description free text, shown at start
 * @param initial     state of each listed machine at t = 0 (unlisted machines start OFF)
 * @param events      timed commands
 */
public record Scenario(String description, Map<String, String> initial, List<Event> events) {

    /** The scenario of Démo 1, shipped inside the jar. */
    public static final String DEFAULT_RESOURCE = "/scenarios/demo1.json";

    public Scenario {
        // LinkedHashMap keeps the order of the file (Map.copyOf would shuffle it in the logs).
        initial = initial == null ? Map.of() : Collections.unmodifiableMap(new LinkedHashMap<>(initial));
        events = events == null ? List.of() : List.copyOf(events);
    }

    /** A timed command. */
    public record Event(String at, String equipment, String command) {

        /** "PT4M" as a Duration; refuses a missing, malformed or negative value. */
        public Duration offset() {
            Duration offset;
            try {
                offset = Duration.parse(at == null ? "" : at);
            } catch (DateTimeParseException error) {
                throw new IllegalArgumentException(
                        "Événement \"" + equipment + "\" : instant illisible '" + at + "' (format attendu : PT4M, PT30S...)");
            }
            if (offset.isNegative()) {
                throw new IllegalArgumentException("Événement \"" + equipment + "\" : instant négatif " + at);
            }
            return offset;
        }
    }

    /** Load the Démo 1 scenario from the jar. */
    public static Scenario loadDefault() {
        try (InputStream input = Scenario.class.getResourceAsStream(DEFAULT_RESOURCE)) {
            if (input == null) {
                throw new IllegalStateException("Scénario par défaut absent du jar : " + DEFAULT_RESOURCE);
            }
            return Json.MAPPER.readValue(input, Scenario.class);
        } catch (IOException error) {
            throw new UncheckedIOException("Scénario par défaut illisible", error);
        }
    }

    /** Load a scenario file given with --scenario. */
    public static Scenario load(Path file) {
        try {
            return Json.MAPPER.readValue(Files.readAllBytes(file), Scenario.class);
        } catch (IOException error) {
            throw new IllegalArgumentException("Scénario illisible : " + file + " (" + error.getMessage() + ")", error);
        }
    }
}

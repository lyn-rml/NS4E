package fr.ensta.ns4e.simulator;

import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * The one JSON reader/writer of the simulator (Jackson).
 *
 * <p>An ObjectMapper is expensive to build and safe to share between threads,
 * so the whole program uses this single instance.
 */
public final class Json {

    /**
     * Unknown fields are ignored: the API may add fields later (it is versioned
     * by /api/v1) without breaking an older simulator.
     */
    public static final ObjectMapper MAPPER = new ObjectMapper()
            .configure(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES, false);

    private Json() {
        // Utility class: no instances.
    }
}

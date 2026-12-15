package fr.ensta.ns4e.simulator.mqtt;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.databind.JsonNode;

/**
 * The JSON payloads exchanged on MQTT (docs/Demo_1, section MQTT).
 * Each record maps one message; @JsonProperty gives the snake_case names on the wire.
 */
public final class Messages {

    private Messages() {
    }

    /**
     * A measurement, on .../{sensor}/data. Example:
     * {"sensor_id": 5, "value": 15.12, "unit": "kW", "ts": "2026-12-15T10:00:05Z"}
     */
    public record Data(
            @JsonProperty("sensor_id") long sensorId,
            double value,
            String unit,
            String ts) {
    }

    /**
     * A command, received on .../{actuator}/cmd. Example:
     * {"actuator_id": 3, "command": "OFF", "value": null, "behavior_id": 41}
     *
     * @param value      optional parameter of the command (JsonNode: any JSON type)
     * @param behaviorId SYSTEM_BEHAVIOR id on the backend side, echoed in the ack
     */
    public record Command(
            @JsonProperty("actuator_id") Long actuatorId,
            String command,
            JsonNode value,
            @JsonProperty("behavior_id") Long behaviorId) {
    }

    /**
     * The answer to a command, on .../{actuator}/ack. Empty fields are not written.
     *
     * @param status     "executed" or "rejected"
     * @param reason     why it was rejected (null when executed)
     * @param executedAt when the machine switched (null when rejected)
     */
    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Ack(
            @JsonProperty("actuator_id") Long actuatorId,
            String command,
            @JsonProperty("behavior_id") Long behaviorId,
            String status,
            String reason,
            @JsonProperty("executed_at") String executedAt) {

        public static final String EXECUTED = "executed";
        public static final String REJECTED = "rejected";
    }
}

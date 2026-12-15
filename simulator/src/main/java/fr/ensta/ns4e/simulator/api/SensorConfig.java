package fr.ensta.ns4e.simulator.api;

import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * A sensor, placed on a node ({@code locationNodeId}) OR on a machine ({@code equipmentId}).
 *
 * @param externalId        the device's own name, e.g. "pompe-3-puissance" (database change 24)
 * @param measuredQuantity  temperature, puissance_electrique, debit, pression, occupation, vibration
 * @param unit              unit of that quantity, sent by the API (database change 11), e.g. "kW"
 * @param behavior          periodique, evenementiel, interrogation
 * @param samplingIntervalS seconds between two messages of a periodic sensor; null otherwise
 * @param degraded          the sensor is marked as failing (US-21, not simulated yet)
 */
public record SensorConfig(
        long id,
        @JsonProperty("location_node_id") Long locationNodeId,
        @JsonProperty("equipment_id") Long equipmentId,
        String name,
        @JsonProperty("external_id") String externalId,
        @JsonProperty("measured_quantity") String measuredQuantity,
        String unit,
        String behavior,
        @JsonProperty("sampling_interval_s") Integer samplingIntervalS,
        boolean degraded) {
}

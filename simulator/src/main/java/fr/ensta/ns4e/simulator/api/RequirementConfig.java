package fr.ensta.ns4e.simulator.api;

import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * A mission requirement of a node, e.g. debit >= 80 m³/h.
 * The API sends decimals as strings ("80"); Jackson converts them to double.
 */
public record RequirementConfig(
        long id,
        String metric,
        String operator,
        @JsonProperty("target_value") double targetValue,
        String unit,
        boolean enabled) {
}

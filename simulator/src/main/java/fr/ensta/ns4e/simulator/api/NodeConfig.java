package fr.ensta.ns4e.simulator.api;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Optional;

/**
 * A zone or station as returned by {@code GET /api/v1/nodes/{id}/config}.
 *
 * <p>A Java {@code record} is a small immutable data class: Java writes the constructor,
 * the getters, equals and hashCode. {@code @JsonProperty} maps the API's snake_case names.
 * Only the fields the simulator needs are listed; the others are ignored (see Json).
 */
public record NodeConfig(
        long id,
        @JsonProperty("company_id") long companyId,
        @JsonProperty("parent_id") Long parentId,
        @JsonProperty("node_type") String nodeType,
        String name,
        String mission,
        List<RequirementConfig> requirements,
        List<SensorConfig> sensors,
        List<EquipmentConfig> equipment,
        List<NodeConfig> stations) {

    /** Compact constructor: a missing list becomes an empty, unmodifiable list. */
    public NodeConfig {
        requirements = requirements == null ? List.of() : List.copyOf(requirements);
        sensors = sensors == null ? List.of() : List.copyOf(sensors);
        equipment = equipment == null ? List.of() : List.copyOf(equipment);
        stations = stations == null ? List.of() : List.copyOf(stations);
    }

    public boolean isStation() {
        return "station".equals(nodeType);
    }

    /** The enabled requirement on {@code metric} (e.g. "debit"), if there is one. */
    public Optional<RequirementConfig> enabledRequirement(String metric) {
        return requirements.stream().filter(r -> r.enabled() && r.metric().equals(metric)).findFirst();
    }
}

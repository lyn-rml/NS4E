package fr.ensta.ns4e.simulator.api;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Map;

/**
 * An actuator of a machine. Its JSON configuration lists the commands it accepts
 * (database change 32), e.g.
 * {"commands": [{"command": "ON", "form": "button"}, {"command": "OFF", "form": "button"}]}.
 *
 * @param externalId the device's own name for this actuator, e.g. "pompe-3-relais"
 */
public record ActuatorConfig(
        long id,
        @JsonProperty("equipment_id") long equipmentId,
        String name,
        @JsonProperty("external_id") String externalId,
        Map<String, Object> configuration) {

    public ActuatorConfig {
        configuration = configuration == null ? Map.of() : Map.copyOf(configuration);
    }

    /** The names of the commands listed in {@code configuration.commands}; empty if none. */
    public List<String> allowedCommands() {
        if (!(configuration.get("commands") instanceof List<?> commands)) {
            return List.of();
        }
        // Each entry is an object {"command": "ON", "form": ...}: keep the command names.
        return commands.stream()
                .filter(entry -> entry instanceof Map<?, ?> map && map.get("command") != null)
                .map(entry -> String.valueOf(((Map<?, ?>) entry).get("command")))
                .toList();
    }
}

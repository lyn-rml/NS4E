package fr.ensta.ns4e.simulator.model;

import java.util.List;

/**
 * An actuator and the machine it switches.
 *
 * @param allowedCommands commands listed in its configuration, e.g. [ON, OFF]
 */
public record ActuatorBinding(long actuatorId, List<String> allowedCommands, EquipmentModel equipment) {

    public ActuatorBinding {
        allowedCommands = List.copyOf(allowedCommands);
    }
}

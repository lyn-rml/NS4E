package fr.ensta.ns4e.simulator.model;

import fr.ensta.ns4e.simulator.api.EquipmentConfig;

/**
 * Chooses the model of a machine from its {@code service} (its type).
 *
 * <p>The nominal values are read from operating_parameters, whose keys are the same
 * quantity codes as the sensors: puissance_electrique (kW), debit (m3/h).
 */
public final class ModelFactory {

    private ModelFactory() {
    }

    /**
     * @throws IllegalArgumentException if a parameter the model needs is missing
     */
    public static EquipmentModel create(EquipmentConfig machine) {
        // switch on a String: the only place that knows machine types. "moteur",
        // "serveur", "lampe" and "autre" are, for now, plain ON/OFF electrical loads.
        return switch (machine.service()) {
            case "pompe" -> new PumpModel(
                    machine.id(), machine.name(),
                    machine.numericParameter(Quantities.POWER),
                    machine.numericParameter(Quantities.FLOW));
            default -> new GenericLoadModel(machine.id(), machine.name(), machine.numericParameter(Quantities.POWER));
        };
    }
}

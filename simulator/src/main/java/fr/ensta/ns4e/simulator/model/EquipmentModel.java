package fr.ensta.ns4e.simulator.model;

import java.util.Map;
import java.util.Set;

/**
 * The behaviour of one simulated machine.
 *
 * <p>One interface, several implementations (PumpModel, GenericLoadModel): the rest of
 * the simulator only talks to this interface, so adding a machine type never changes
 * the engine. The machine type comes from the data (EQUIPMENT.service), not from the code.
 */
public interface EquipmentModel {

    long equipmentId();

    String name();

    boolean isOn();

    /** Turn the machine ON (true) or OFF (false). Called from the MQTT thread and the scenario. */
    void switchTo(boolean on);

    /** The quantities this machine can produce, e.g. {puissance_electrique, debit}. */
    Set<String> quantities();

    /**
     * The values of the machine now, by quantity, e.g. {puissance_electrique=15.1, debit=39.8}.
     * Computed once per tick, so all sensors of one machine see the same state.
     */
    Map<String, Double> read(Noise noise);
}

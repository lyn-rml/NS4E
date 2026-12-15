package fr.ensta.ns4e.simulator.model;

import java.util.Map;
import java.util.Set;

/**
 * A pump (service "pompe"): when ON it draws its nominal power and delivers its
 * nominal flow, each with a little noise; when OFF both are zero.
 */
public final class PumpModel extends SwitchableEquipment {

    private final double nominalPowerKw;
    private final double nominalFlowM3h;

    /**
     * @param nominalPowerKw operating_parameters.puissance (15 kW in Démo 1)
     * @param nominalFlowM3h operating_parameters.debit_nominal (40 m³/h in Démo 1)
     */
    public PumpModel(long equipmentId, String name, double nominalPowerKw, double nominalFlowM3h) {
        super(equipmentId, name);
        this.nominalPowerKw = nominalPowerKw;
        this.nominalFlowM3h = nominalFlowM3h;
    }

    @Override
    public Set<String> quantities() {
        return Set.of(Quantities.POWER, Quantities.FLOW);
    }

    @Override
    public Map<String, Double> read(Noise noise) {
        boolean running = isOn(); // read the state ONCE so power and flow always agree
        return Map.of(
                Quantities.POWER, running ? noise.apply(nominalPowerKw) : 0.0,
                Quantities.FLOW, running ? noise.apply(nominalFlowM3h) : 0.0);
    }
}

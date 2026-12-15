package fr.ensta.ns4e.simulator.model;

import java.util.Map;
import java.util.Set;

/**
 * Any machine without a dedicated model (lamp, compressor...): an ON/OFF electrical load.
 * It only produces a power value. This is what lets a user add a free-type machine on
 * the StationBuilder screen and still see it consume energy.
 */
public final class GenericLoadModel extends SwitchableEquipment {

    private final double nominalPowerKw;

    public GenericLoadModel(long equipmentId, String name, double nominalPowerKw) {
        super(equipmentId, name);
        this.nominalPowerKw = nominalPowerKw;
    }

    @Override
    public Set<String> quantities() {
        return Set.of(Quantities.POWER);
    }

    @Override
    public Map<String, Double> read(Noise noise) {
        return Map.of(Quantities.POWER, isOn() ? noise.apply(nominalPowerKw) : 0.0);
    }
}

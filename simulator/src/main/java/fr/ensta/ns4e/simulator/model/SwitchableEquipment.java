package fr.ensta.ns4e.simulator.model;

/**
 * Shared part of every ON/OFF machine: identity and switch state.
 *
 * <p>{@code volatile}: the state is written by the MQTT thread (a command) and read by
 * the scheduler thread (the 5 s tick). volatile guarantees the reader sees the last
 * write, without locks. A plain boolean could stay "stuck" in one thread's cache.
 */
abstract class SwitchableEquipment implements EquipmentModel {

    private final long equipmentId;
    private final String name;
    private volatile boolean on; // every machine starts OFF; the scenario sets the initial state

    SwitchableEquipment(long equipmentId, String name) {
        this.equipmentId = equipmentId;
        this.name = name;
    }

    @Override
    public long equipmentId() {
        return equipmentId;
    }

    @Override
    public String name() {
        return name;
    }

    @Override
    public boolean isOn() {
        return on;
    }

    @Override
    public void switchTo(boolean on) {
        this.on = on;
    }
}

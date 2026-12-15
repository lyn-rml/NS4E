package fr.ensta.ns4e.simulator.model;

/**
 * Codes of the measured quantities the simulator produces (same values as
 * measured_quantity.code in the database).
 *
 * <p>Units are NOT listed here: the API sends each sensor's unit, read from the
 * measured_quantity table, so the database stays the only place that knows them.
 */
public final class Quantities {

    public static final String POWER = "puissance_electrique";
    public static final String FLOW = "debit";
    public static final String PRESSURE = "pression";

    private Quantities() {
    }
}

package fr.ensta.ns4e.simulator.model;

/**
 * Pressure of the station's network, from the total flow of its pumps.
 *
 * <pre>
 *   p = 2.4 × min(Q / Qd, 1) + 0.6 × max(0, (Q − Qd) / Qd)        (bar)
 * </pre>
 * Q is the total flow, Qd the flow the mission needs (the "debit" requirement, 80 m³/h).
 * Below the demand, pressure rises with the flow; at the demand it reaches 2.4 bar;
 * above it, each extra m³/h adds little pressure. With Qd = 80:
 * 1 pump (40) → 1.2 bar, 2 pumps (80) → 2.4 bar, 3 pumps (120) → 2.7 bar.
 *
 * <p>So the third pump costs 15 kW for only +0.3 bar: the waste the agents must find,
 * while removing it keeps the mission (pressure ≥ 2 bar).
 */
public final class StationPhysics {

    static final double PRESSURE_AT_DEMAND_BAR = 2.4;
    static final double EXTRA_PRESSURE_PER_DEMAND_BAR = 0.6;

    private final double demandFlowM3h;

    /**
     * @param demandFlowM3h the flow the mission needs; must be positive
     */
    public StationPhysics(double demandFlowM3h) {
        if (demandFlowM3h <= 0) {
            throw new IllegalArgumentException("Le débit demandé doit être positif : " + demandFlowM3h);
        }
        this.demandFlowM3h = demandFlowM3h;
    }

    /** Pressure in bar for a total flow in m³/h (before noise). */
    public double pressure(double totalFlowM3h) {
        double ratio = Math.max(0.0, totalFlowM3h) / demandFlowM3h;
        return PRESSURE_AT_DEMAND_BAR * Math.min(ratio, 1.0)
                + EXTRA_PRESSURE_PER_DEMAND_BAR * Math.max(0.0, ratio - 1.0);
    }
}

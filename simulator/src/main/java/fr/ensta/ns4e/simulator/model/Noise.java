package fr.ensta.ns4e.simulator.model;

import java.util.Random;

/**
 * Small random variation added to the nominal values, so the measurements look real
 * (a real pump never draws exactly 15.000 kW).
 *
 * <p>The random source is given from outside ("injected"): with a fixed seed the same
 * run gives the same numbers, which makes tests and demo replays reproducible.
 */
public final class Noise {

    /** ±1 % around the nominal value. */
    public static final double DEFAULT_RELATIVE = 0.01;

    private final Random random;
    private final double relative;

    private Noise(Random random, double relative) {
        this.random = random;
        this.relative = relative;
    }

    /** Different numbers at every run. */
    public static Noise random() {
        return new Noise(new Random(), DEFAULT_RELATIVE);
    }

    /** The same numbers for the same seed. */
    public static Noise seeded(long seed) {
        return new Noise(new Random(seed), DEFAULT_RELATIVE);
    }

    /** No variation at all: exact nominal values (for tests). */
    public static Noise none() {
        return new Noise(new Random(0), 0.0);
    }

    /**
     * Returns {@code value} changed by a random factor in [1 - relative, 1 + relative].
     * Zero stays zero: a stopped pump draws no power, not "0.003 kW".
     *
     * <p>synchronized: java.util.Random is thread-safe but contended; one lock keeps it simple.
     */
    public synchronized double apply(double value) {
        if (value == 0.0 || relative == 0.0) {
            return value;
        }
        double factor = 1.0 + (random.nextDouble() * 2.0 - 1.0) * relative;
        return value * factor;
    }
}

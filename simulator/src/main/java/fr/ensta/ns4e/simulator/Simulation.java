package fr.ensta.ns4e.simulator;

import com.fasterxml.jackson.core.JsonProcessingException;
import fr.ensta.ns4e.simulator.model.Measurement;
import fr.ensta.ns4e.simulator.model.Noise;
import fr.ensta.ns4e.simulator.model.StationModel;
import fr.ensta.ns4e.simulator.mqtt.MessageBus;
import fr.ensta.ns4e.simulator.mqtt.Messages;
import fr.ensta.ns4e.simulator.scenario.ScenarioRunner;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * The heart of the simulator: every 5 s ("tick"), play the scenario events that are due,
 * measure every sensor, and publish the values on MQTT.
 *
 * <p>The clock is injected: in production it is the real clock, in tests a clock the test
 * moves by hand, so "4 minutes later" takes no time at all.
 */
public final class Simulation implements AutoCloseable {

    private static final Logger LOG = Logger.getLogger(Simulation.class.getName());

    /** One measurement per sensor every 5 s (Démo 1: "périodique, 5 s"). */
    public static final Duration TICK = Duration.ofSeconds(5);

    private final StationModel station;
    private final ScenarioRunner scenario;
    private final MessageBus bus;
    private final Clock clock;
    private final Noise noise;
    // One background thread runs the ticks; "daemon" so it never blocks the JVM from exiting.
    private final ScheduledExecutorService scheduler = Executors.newSingleThreadScheduledExecutor(runnable -> {
        Thread thread = new Thread(runnable, "simulation-tick");
        thread.setDaemon(true);
        return thread;
    });
    private Instant startedAt;

    public Simulation(StationModel station, ScenarioRunner scenario, MessageBus bus, Clock clock, Noise noise) {
        this.station = station;
        this.scenario = scenario;
        this.bus = bus;
        this.clock = clock;
        this.noise = noise;
        // Démo 1 uses one tick for every sensor. A different interval is stored in the
        // database but not honoured yet: say so instead of ignoring it silently.
        station.sensorsNotEvery(TICK.toSeconds()).forEach((name, interval) -> LOG.warning(() ->
                "Capteur \"" + name + "\" : intervalle de " + interval + " s, simulé toutes les "
                        + TICK.toSeconds() + " s."));
    }

    /** Start the clock (t = 0) and set the initial states, without scheduling ticks (tests call tick()). */
    void begin() {
        startedAt = clock.instant();
        scenario.applyInitial();
    }

    /** Start for real: t = 0 now, then one tick immediately and every 5 s. */
    public void start() {
        begin();
        scheduler.scheduleAtFixedRate(this::safeTick, 0, TICK.toMillis(), TimeUnit.MILLISECONDS);
        LOG.info(() -> "Simulation démarrée : " + station.sensorCount() + " capteurs toutes les "
                + TICK.toSeconds() + " s.");
    }

    /**
     * One tick: scenario first (so a machine switched at 4:00 is measured ON at 4:00),
     * then the measurements.
     *
     * @return the measurements published
     */
    List<Measurement> tick() {
        Instant now = clock.instant();
        scenario.applyDue(Duration.between(startedAt, now));
        List<Measurement> measurements = station.measure(now, noise);
        for (Measurement measurement : measurements) {
            bus.publish(measurement.topic(), toJson(measurement), MessageBus.QOS_MEASUREMENT);
        }
        return measurements;
    }

    /**
     * A scheduled task that throws is silently CANCELLED by ScheduledExecutorService:
     * the simulation would stop publishing with no message. Catching here keeps it alive.
     */
    private void safeTick() {
        try {
            tick();
        } catch (RuntimeException error) {
            LOG.log(Level.SEVERE, "Erreur pendant un tick : la simulation continue", error);
        }
    }

    private static byte[] toJson(Measurement measurement) {
        // Two decimals are enough (15.12 kW) and keep the messages short.
        double rounded = Math.round(measurement.value() * 100.0) / 100.0;
        // Millisecond precision is plenty for a value every 5 s (the clock gives nanoseconds).
        String timestamp = measurement.measuredAt().truncatedTo(ChronoUnit.MILLIS).toString();
        Messages.Data data = new Messages.Data(measurement.sensorId(), rounded, measurement.unit(), timestamp);
        try {
            return Json.MAPPER.writeValueAsBytes(data);
        } catch (JsonProcessingException error) {
            throw new IllegalStateException("Mesure impossible à écrire en JSON", error);
        }
    }

    @Override
    public void close() {
        scheduler.shutdownNow();
    }
}

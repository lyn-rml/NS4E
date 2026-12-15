package fr.ensta.ns4e.simulator;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import fr.ensta.ns4e.simulator.model.Measurement;
import fr.ensta.ns4e.simulator.model.Noise;
import fr.ensta.ns4e.simulator.model.StationModel;
import fr.ensta.ns4e.simulator.mqtt.MessageBus;
import fr.ensta.ns4e.simulator.scenario.Scenario;
import fr.ensta.ns4e.simulator.scenario.ScenarioRunner;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/** The whole engine with the real Démo 1 scenario, on a clock the test moves by hand. */
class SimulationTest {

    private static final Instant START = Instant.parse("2026-12-15T10:00:00Z");

    private MutableClock clock;
    private FakeBus bus;
    private StationModel station;
    private Simulation simulation;

    @BeforeEach
    void setUp() {
        clock = new MutableClock(START);
        bus = new FakeBus();
        station = StationModel.from(TestData.demoStation());
        ScenarioRunner runner = new ScenarioRunner(Scenario.loadDefault(), station);
        simulation = new Simulation(station, runner, bus, clock, Noise.none());
        simulation.begin();
    }

    private double totalPowerAt(Duration elapsed) {
        clock.advance(elapsed.minus(Duration.between(START, clock.instant())));
        return simulation.tick().stream().filter(m -> m.unit().equals("kW")).mapToDouble(Measurement::value).sum();
    }

    @Test
    void pumpThreeStartsAtFourMinutes() {
        assertEquals(30.0, totalPowerAt(Duration.ZERO), 1e-9);
        assertEquals(30.0, totalPowerAt(Duration.ofMinutes(3).plusSeconds(55)), 1e-9); // still 2 pumps
        assertEquals(45.0, totalPowerAt(Duration.ofMinutes(4)), 1e-9);                  // pump 3 ON
    }

    @Test
    void eachTickPublishesSevenMeasurementsWithQosZero() {
        simulation.tick();

        assertEquals(7, bus.published.size());
        assertTrue(bus.published.stream().allMatch(p -> p.qos() == MessageBus.QOS_MEASUREMENT));
        FakeBus.Published pressure = bus.published.stream()
                .filter(p -> p.topic().equals("ns4e/1/1/2/_/27/data")).findFirst().orElseThrow();
        assertEquals(27, pressure.json().get("sensor_id").asLong());
        assertEquals(2.4, pressure.json().get("value").asDouble(), 1e-9);
        assertEquals("bar", pressure.json().get("unit").asText());
        assertEquals("2026-12-15T10:00:00Z", pressure.json().get("ts").asText());
    }

    @Test
    void scenarioWithUnknownMachineFailsBeforeStarting() {
        Scenario typo = new Scenario(null, Map.of("Pompe 4", "ON"), List.of());
        IllegalArgumentException error = assertThrows(IllegalArgumentException.class,
                () -> new ScenarioRunner(typo, station));
        assertTrue(error.getMessage().contains("Pompe 4"));
    }

    @Test
    void scenarioWithBadTimeFailsBeforeStarting() {
        Scenario badTime = new Scenario(null, Map.of(), List.of(new Scenario.Event("4 minutes", "Pompe 3", "ON")));
        assertThrows(IllegalArgumentException.class, () -> new ScenarioRunner(badTime, station));
    }
}

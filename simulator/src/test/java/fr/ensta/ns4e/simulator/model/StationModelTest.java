package fr.ensta.ns4e.simulator.model;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import fr.ensta.ns4e.simulator.TestData;
import fr.ensta.ns4e.simulator.api.EquipmentConfig;
import fr.ensta.ns4e.simulator.api.NodeConfig;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** The physics of Démo 1: 2 pumps are enough, the 3rd only wastes energy. */
class StationModelTest {

    private static final Instant NOW = Instant.parse("2026-12-15T10:00:00Z");
    private static final double EPS = 1e-9;

    private static StationModel stationWithPumpsOn(int pumpsOn) {
        StationModel station = StationModel.from(TestData.demoStation());
        for (int number = 1; number <= 3; number++) {
            station.machineNamed("Pompe " + number).orElseThrow().switchTo(number <= pumpsOn);
        }
        return station;
    }

    /** Sum of the values of one unit (kW or m³/h), and the pressure (bar). */
    private static double total(List<Measurement> measurements, String unit) {
        return measurements.stream().filter(m -> m.unit().equals(unit)).mapToDouble(Measurement::value).sum();
    }

    @Test
    void twoPumpsGiveThirtyKilowattsEightyCubicMetresAndTwoPointFourBar() {
        List<Measurement> values = stationWithPumpsOn(2).measure(NOW, Noise.none());

        assertEquals(7, values.size());
        assertEquals(30.0, total(values, "kW"), EPS);
        assertEquals(80.0, total(values, "m3/h"), EPS);
        assertEquals(2.4, total(values, "bar"), EPS);
    }

    @Test
    void threePumpsWasteFifteenKilowattsForLittlePressure() {
        List<Measurement> values = stationWithPumpsOn(3).measure(NOW, Noise.none());

        assertEquals(45.0, total(values, "kW"), EPS);
        assertEquals(120.0, total(values, "m3/h"), EPS);
        assertEquals(2.7, total(values, "bar"), EPS);
    }

    @Test
    void onePumpBreaksTheMission() {
        List<Measurement> values = stationWithPumpsOn(1).measure(NOW, Noise.none());

        assertEquals(40.0, total(values, "m3/h"), EPS); // < 80: the debit requirement fails
        assertEquals(1.2, total(values, "bar"), EPS);   // < 2: the pressure requirement fails
    }

    @Test
    void stoppedPumpReadsExactlyZeroEvenWithNoise() {
        StationModel station = stationWithPumpsOn(2);
        List<Measurement> values = station.measure(NOW, Noise.seeded(42));

        values.stream().filter(m -> m.sensorId() == 25 || m.sensorId() == 26) // pump 3's sensors
                .forEach(m -> assertEquals(0.0, m.value()));
    }

    @Test
    void noiseStaysWithinOnePercent() {
        PumpModel pump = new PumpModel(1, "P", 15, 40);
        pump.switchTo(true);
        Noise noise = Noise.seeded(7);
        for (int i = 0; i < 1_000; i++) {
            Map<String, Double> reading = pump.read(noise);
            assertTrue(Math.abs(reading.get(Quantities.POWER) - 15) <= 0.15 + EPS);
            assertTrue(Math.abs(reading.get(Quantities.FLOW) - 40) <= 0.40 + EPS);
        }
    }

    @Test
    void sameSeedGivesSameValues() {
        List<Measurement> first = stationWithPumpsOn(2).measure(NOW, Noise.seeded(1));
        List<Measurement> second = stationWithPumpsOn(2).measure(NOW, Noise.seeded(1));
        assertEquals(first, second);
    }

    @Test
    void everyServiceButPompeIsAGenericLoad() {
        EquipmentConfig lamp = new EquipmentConfig(50, "Éclairage A", "lampe", Map.of("puissance_electrique", 0.5), List.of(), List.of());
        EquipmentConfig freeType = new EquipmentConfig(52, "Compresseur A", "autre", Map.of("puissance_electrique", 22), List.of(), List.of());
        assertTrue(ModelFactory.create(lamp) instanceof GenericLoadModel);
        assertTrue(ModelFactory.create(freeType) instanceof GenericLoadModel); // mockup 5, "type libre"
    }

    @Test
    void missingParameterIsAClearError() {
        EquipmentConfig pump = new EquipmentConfig(51, "Pompe X", "pompe", Map.of("puissance_electrique", 15), List.of(), List.of());
        IllegalArgumentException error = assertThrows(IllegalArgumentException.class, () -> ModelFactory.create(pump));
        assertTrue(error.getMessage().contains("debit"));
    }

    @Test
    void pressureSensorNeedsAFlowRequirement() {
        NodeConfig demo = TestData.demoStation();
        NodeConfig withoutRequirement = new NodeConfig(demo.id(), demo.companyId(), demo.parentId(), demo.nodeType(),
                demo.name(), demo.mission(), List.of(), demo.sensors(), demo.equipment(), List.of());
        assertThrows(IllegalArgumentException.class, () -> StationModel.from(withoutRequirement));
    }
}

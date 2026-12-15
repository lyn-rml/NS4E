package fr.ensta.ns4e.simulator;

import fr.ensta.ns4e.simulator.api.ActuatorConfig;
import fr.ensta.ns4e.simulator.api.EquipmentConfig;
import fr.ensta.ns4e.simulator.api.NodeConfig;
import fr.ensta.ns4e.simulator.api.RequirementConfig;
import fr.ensta.ns4e.simulator.api.SensorConfig;
import java.util.List;
import java.util.Map;

/**
 * The Démo 1 station, built in memory with the same shape as the API answer (database v2):
 * company 1, zone 1, station 2; pumps 11, 12, 13 (15 kW, 40 m3/h); actuators 31, 32, 33;
 * sensors 21–26 on the pumps (power, flow) and 27 (pressure) on the station; debit >= 80.
 */
public final class TestData {

    public static final long STATION_ID = 2;
    public static final long PUMP_3_ACTUATOR = 33;

    private TestData() {
    }

    public static NodeConfig demoStation() {
        return demoStation(List.of("ON", "OFF"));
    }

    /** Same station, with the given commands on every actuator. */
    public static NodeConfig demoStation(List<String> commands) {
        List<EquipmentConfig> pumps = List.of(pump(1, commands), pump(2, commands), pump(3, commands));
        return new NodeConfig(
                STATION_ID, 1, 1L, "station", "Station de pompage", "pompage d'eau",
                List.of(new RequirementConfig(1, "debit", ">=", 80, "m3/h", true),
                        new RequirementConfig(2, "pression", ">=", 2, "bar", true)),
                List.of(sensor(27, STATION_ID, null, "Pression station", "station-pression", "pression", "bar")),
                pumps,
                List.of());
    }

    private static EquipmentConfig pump(int number, List<String> commands) {
        long id = 10 + number;
        // Commands as objects, like the API sends them (database change 32).
        List<Map<String, String>> commandObjects = commands.stream()
                .map(command -> Map.of("command", command, "form", "button"))
                .toList();
        return new EquipmentConfig(
                id, "Pompe " + number, "pompe",
                Map.of("puissance_electrique", 15, "debit", 40, "pression", 2.5),
                List.of(sensor(19 + 2L * number, null, id, "Puissance pompe " + number,
                                "pompe-" + number + "-puissance", "puissance_electrique", "kW"),
                        sensor(20 + 2L * number, null, id, "Débit pompe " + number,
                                "pompe-" + number + "-debit", "debit", "m3/h")),
                List.of(new ActuatorConfig(30 + number, id, "Relais pompe " + number, "pompe-" + number + "-relais",
                        Map.of("commands", commandObjects))));
    }

    private static SensorConfig sensor(long id, Long nodeId, Long equipmentId, String name, String externalId,
                                       String quantity, String unit) {
        return new SensorConfig(id, nodeId, equipmentId, name, externalId, quantity, unit, "periodique", 5, false);
    }
}

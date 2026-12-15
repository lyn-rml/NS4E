package fr.ensta.ns4e.simulator.model;

import fr.ensta.ns4e.simulator.api.ActuatorConfig;
import fr.ensta.ns4e.simulator.api.EquipmentConfig;
import fr.ensta.ns4e.simulator.api.NodeConfig;
import fr.ensta.ns4e.simulator.api.RequirementConfig;
import fr.ensta.ns4e.simulator.api.SensorConfig;
import fr.ensta.ns4e.simulator.mqtt.Topics;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.logging.Logger;

/**
 * The simulated node (a station in Démo 1): its machines, its sensors and its actuators,
 * built from the API configuration. One call to {@link #measure} gives every sensor's value.
 */
public final class StationModel {

    private static final Logger LOG = Logger.getLogger(StationModel.class.getName());

    /** A sensor, its topic, and the machine that feeds it (null: a sensor on the node). */
    private record SensorBinding(SensorConfig sensor, String topic, EquipmentModel source) {
    }

    private final NodeConfig node;
    private final Map<Long, EquipmentModel> machines;      // by equipment id, in config order
    private final List<SensorBinding> sensors;
    private final Map<Long, ActuatorBinding> actuators;    // by actuator id
    private final StationPhysics physics;                  // null if no pressure sensor

    private StationModel(NodeConfig node, Map<Long, EquipmentModel> machines, List<SensorBinding> sensors,
                         Map<Long, ActuatorBinding> actuators, StationPhysics physics) {
        this.node = node;
        this.machines = machines;
        this.sensors = sensors;
        this.actuators = actuators;
        this.physics = physics;
    }

    /**
     * Build the model of {@code node}.
     *
     * <p>Sensors whose quantity this simulator cannot produce (e.g. a temperature sensor)
     * are skipped with a warning, instead of publishing invented numbers.
     *
     * @throws IllegalArgumentException if the configuration cannot be simulated
     */
    public static StationModel from(NodeConfig node) {
        if (!node.stations().isEmpty()) {
            LOG.warning(() -> "Le nœud \"" + node.name() + "\" a des stations : seul le nœud lui-même est simulé.");
        }

        Map<Long, EquipmentModel> machines = new LinkedHashMap<>();
        Map<Long, ActuatorBinding> actuators = new HashMap<>();
        List<SensorBinding> sensors = new ArrayList<>();

        for (EquipmentConfig machine : node.equipment()) {
            EquipmentModel model = ModelFactory.create(machine);
            machines.put(machine.id(), model);
            for (ActuatorConfig actuator : machine.actuators()) {
                actuators.put(actuator.id(), new ActuatorBinding(actuator.id(), actuator.allowedCommands(), model));
            }
            for (SensorConfig sensor : machine.sensors()) {
                if (model.quantities().contains(sensor.measuredQuantity())) {
                    sensors.add(new SensorBinding(sensor, Topics.sensorData(node, machine.id(), sensor.id()), model));
                } else {
                    warnSkipped(sensor, machine.name());
                }
            }
        }

        StationPhysics physics = null;
        for (SensorConfig sensor : node.sensors()) {
            if (Quantities.PRESSURE.equals(sensor.measuredQuantity())) {
                physics = physicsOf(node);
                sensors.add(new SensorBinding(sensor, Topics.sensorData(node, null, sensor.id()), null));
            } else {
                warnSkipped(sensor, node.name());
            }
        }
        return new StationModel(node, machines, List.copyOf(sensors), actuators, physics);
    }

    /** The pressure model needs the flow the mission requires: the enabled "debit" requirement. */
    private static StationPhysics physicsOf(NodeConfig node) {
        double demand = node.enabledRequirement(Quantities.FLOW)
                .map(RequirementConfig::targetValue)
                .orElseThrow(() -> new IllegalArgumentException(
                        "Nœud \"" + node.name() + "\" : un capteur de pression demande un besoin activé sur le débit."));
        return new StationPhysics(demand);
    }

    private static void warnSkipped(SensorConfig sensor, String placeName) {
        LOG.warning(() -> "Capteur " + sensor.id() + " (" + sensor.measuredQuantity() + ") sur \"" + placeName
                + "\" : grandeur non simulée, capteur ignoré.");
    }

    /**
     * Every sensor's value at {@code now}.
     *
     * <p>Each machine is read once, then its sensors share that reading: the power and the
     * flow of one pump always describe the same state, even if a command arrives meanwhile.
     */
    public List<Measurement> measure(Instant now, Noise noise) {
        Map<Long, Map<String, Double>> readings = new HashMap<>();
        double totalFlow = 0.0;
        for (EquipmentModel machine : machines.values()) {
            Map<String, Double> values = machine.read(noise);
            readings.put(machine.equipmentId(), values);
            totalFlow += values.getOrDefault(Quantities.FLOW, 0.0);
        }

        List<Measurement> measurements = new ArrayList<>(sensors.size());
        for (SensorBinding binding : sensors) {
            String quantity = binding.sensor().measuredQuantity();
            double value = binding.source() == null
                    ? noise.apply(physics.pressure(totalFlow))
                    : readings.get(binding.source().equipmentId()).get(quantity);
            measurements.add(new Measurement(
                    binding.sensor().id(), binding.topic(), value, unitOf(binding.sensor()), now));
        }
        return measurements;
    }

    /** The unit sent by the API (from the database's measured_quantity table). */
    private static String unitOf(SensorConfig sensor) {
        return sensor.unit() == null ? "" : sensor.unit();
    }

    /** Periodic sensors whose interval differs from {@code tickSeconds}: (name, interval). */
    public Map<String, Integer> sensorsNotEvery(long tickSeconds) {
        Map<String, Integer> different = new LinkedHashMap<>();
        for (SensorBinding binding : sensors) {
            Integer interval = binding.sensor().samplingIntervalS();
            if (interval != null && interval != tickSeconds) {
                different.put(binding.sensor().name(), interval);
            }
        }
        return different;
    }

    public Optional<ActuatorBinding> actuator(long actuatorId) {
        return Optional.ofNullable(actuators.get(actuatorId));
    }

    public Optional<EquipmentModel> machineNamed(String name) {
        return machines.values().stream().filter(machine -> machine.name().equals(name)).findFirst();
    }

    public List<EquipmentModel> machines() {
        return List.copyOf(machines.values());
    }

    public NodeConfig node() {
        return node;
    }

    public int sensorCount() {
        return sensors.size();
    }

    /** A few lines describing what will be simulated, printed at start. */
    public String summary() {
        StringBuilder text = new StringBuilder();
        text.append(node.isStation() ? "Station" : "Zone").append(" \"").append(node.name()).append("\" (id ")
                .append(node.id()).append(", mission : ").append(node.mission()).append(")\n");
        for (EquipmentModel machine : machines.values()) {
            text.append("  - ").append(machine.name()).append(" [").append(machine.getClass().getSimpleName())
                    .append("] mesures : ").append(machine.quantities()).append('\n');
        }
        text.append("  ").append(sensors.size()).append(" capteurs publiés, ")
                .append(actuators.size()).append(" actionneurs");
        return text.toString();
    }
}

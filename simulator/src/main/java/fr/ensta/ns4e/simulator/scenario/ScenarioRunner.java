package fr.ensta.ns4e.simulator.scenario;

import fr.ensta.ns4e.simulator.model.EquipmentModel;
import fr.ensta.ns4e.simulator.model.StationModel;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.logging.Logger;

/**
 * Plays a Scenario on a StationModel: the initial states, then each event when its time comes.
 *
 * <p>The runner has no clock of its own: the simulation tells it how much time has passed
 * ({@link #applyDue}). That is what lets a test jump to "3 min 55 s" instantly.
 */
public final class ScenarioRunner {

    private static final Logger LOG = Logger.getLogger(ScenarioRunner.class.getName());

    /** A validated event: machine found, command known, time parsed. */
    private record Step(Duration offset, EquipmentModel machine, boolean on) {
    }

    private final Scenario scenario;
    private final Map<EquipmentModel, Boolean> initialStates;
    private final List<Step> steps; // sorted by time
    private int nextStep;            // only used by the simulation thread

    /**
     * Check the whole scenario against the station BEFORE starting, so a typo in a
     * machine name fails now, not 4 minutes into the demo.
     *
     * @throws IllegalArgumentException on an unknown machine, command or time
     */
    public ScenarioRunner(Scenario scenario, StationModel station) {
        this.scenario = scenario;
        this.initialStates = new LinkedHashMap<>();
        scenario.initial().forEach((name, command) -> initialStates.put(machine(station, name), isOn(command, name)));

        List<Step> parsed = new ArrayList<>();
        for (Scenario.Event event : scenario.events()) {
            parsed.add(new Step(event.offset(), machine(station, event.equipment()), isOn(event.command(), event.equipment())));
        }
        parsed.sort(Comparator.comparing(Step::offset));
        this.steps = List.copyOf(parsed);
    }

    private static EquipmentModel machine(StationModel station, String name) {
        return station.machineNamed(name).orElseThrow(() -> new IllegalArgumentException(
                "Scénario : équipement \"" + name + "\" absent de la station " + station.machines().stream()
                        .map(EquipmentModel::name).toList()));
    }

    private static boolean isOn(String command, String name) {
        return switch (command == null ? "" : command) {
            case "ON" -> true;
            case "OFF" -> false;
            default -> throw new IllegalArgumentException(
                    "Scénario : commande '" + command + "' pour \"" + name + "\" (ON ou OFF attendu)");
        };
    }

    /** Set every listed machine to its initial state (t = 0). */
    public void applyInitial() {
        if (scenario.description() != null) {
            LOG.info(() -> "Scénario : " + scenario.description());
        }
        initialStates.forEach((machine, on) -> {
            machine.switchTo(on);
            LOG.info(() -> "t=00:00 " + machine.name() + " -> " + (on ? "ON" : "OFF"));
        });
    }

    /**
     * Apply every event whose time has come.
     *
     * @param elapsed time since the start of the simulation
     * @return how many events were applied now
     */
    public int applyDue(Duration elapsed) {
        int applied = 0;
        while (nextStep < steps.size() && steps.get(nextStep).offset().compareTo(elapsed) <= 0) {
            Step step = steps.get(nextStep++);
            step.machine().switchTo(step.on());
            LOG.info(() -> String.format("t=%02d:%02d scénario : %s -> %s", elapsed.toMinutes(),
                    elapsed.toSecondsPart(), step.machine().name(), step.on() ? "ON" : "OFF"));
            applied++;
        }
        return applied;
    }

    /** Number of events not played yet. */
    public int remaining() {
        return steps.size() - nextStep;
    }
}

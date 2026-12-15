package fr.ensta.ns4e.simulator.api;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Map;

/**
 * A machine with its sensors and actuators.
 *
 * @param service             machine type, from a fixed list: pompe, moteur, serveur, lampe, autre
 * @param operatingParameters keys are quantity codes, values in their unit (database change 22),
 *                            e.g. {"puissance_electrique": 15, "debit": 40, "pression": 2.5}
 */
public record EquipmentConfig(
        long id,
        String name,
        String service,
        @JsonProperty("operating_parameters") Map<String, Object> operatingParameters,
        List<SensorConfig> sensors,
        List<ActuatorConfig> actuators) {

    public EquipmentConfig {
        operatingParameters = operatingParameters == null ? Map.of() : Map.copyOf(operatingParameters);
        sensors = sensors == null ? List.of() : List.copyOf(sensors);
        actuators = actuators == null ? List.of() : List.copyOf(actuators);
    }

    /**
     * A numeric operating parameter.
     *
     * @throws IllegalArgumentException if it is missing or not a number, with a message
     *                                  that names the machine, so the config can be fixed
     */
    public double numericParameter(String key) {
        if (operatingParameters.get(key) instanceof Number number) {
            return number.doubleValue();
        }
        throw new IllegalArgumentException(
                "Équipement \"" + name + "\" : paramètre numérique '" + key + "' manquant dans operating_parameters.");
    }
}

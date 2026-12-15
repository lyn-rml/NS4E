package fr.ensta.ns4e.simulator.api;

import com.fasterxml.jackson.core.JsonProcessingException;
import fr.ensta.ns4e.simulator.Json;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

/**
 * Reads the configuration of a node from the NS4E API.
 *
 * <p>Uses Java's built-in HTTP client (java.net.http): no extra library. The simulator
 * cannot log in with an e-mail code, so it sends its service key in X-NS4E-Service-Key;
 * the API accepts that key on this one read-only endpoint only.
 */
public final class ApiClient {

    static final String SERVICE_KEY_HEADER = "X-NS4E-Service-Key";
    private static final Duration TIMEOUT = Duration.ofSeconds(10);

    private final HttpClient http;
    private final String baseUrl;
    private final String serviceKey;

    /**
     * @param baseUrl    e.g. http://localhost:8000/api/v1
     * @param serviceKey NS4E_SIMULATOR_API_KEY
     */
    public ApiClient(URI baseUrl, String serviceKey) {
        this.http = HttpClient.newBuilder().connectTimeout(TIMEOUT).build();
        this.baseUrl = baseUrl.toString().replaceAll("/+$", ""); // no trailing slash
        this.serviceKey = serviceKey;
    }

    /**
     * {@code GET /nodes/{nodeId}/config}.
     *
     * @throws ApiException with a message that tells the user what to check
     */
    public NodeConfig fetchNodeConfig(long nodeId) throws ApiException {
        URI uri = URI.create(baseUrl + "/nodes/" + nodeId + "/config");
        HttpRequest request = HttpRequest.newBuilder(uri)
                .timeout(TIMEOUT)
                .header("Accept", "application/json")
                .header(SERVICE_KEY_HEADER, serviceKey)
                .GET()
                .build();

        HttpResponse<String> response;
        try {
            response = http.send(request, HttpResponse.BodyHandlers.ofString());
        } catch (IOException error) {
            throw new ApiException("API injoignable sur " + uri + " : l'API (uvicorn) est-elle lancée ?", error);
        } catch (InterruptedException error) {
            // Restore the flag so the caller still knows the thread was asked to stop.
            Thread.currentThread().interrupt();
            throw new ApiException("Chargement de la configuration interrompu.", error);
        }

        return switch (response.statusCode()) {
            case 200 -> parse(response.body());
            case 401 -> throw new ApiException("Clé de service refusée : vérifiez NS4E_SIMULATOR_API_KEY dans .env.");
            case 404 -> throw new ApiException("Nœud " + nodeId + " introuvable dans l'API.");
            default -> throw new ApiException("Réponse inattendue de l'API : HTTP " + response.statusCode() + ".");
        };
    }

    private static NodeConfig parse(String body) throws ApiException {
        try {
            return Json.MAPPER.readValue(body, NodeConfig.class);
        } catch (JsonProcessingException error) {
            throw new ApiException("Configuration illisible : " + error.getOriginalMessage(), error);
        }
    }
}

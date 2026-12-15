package fr.ensta.ns4e.simulator.api;

/** The API could not give the configuration; the message says what to do. */
public class ApiException extends Exception {

    private static final long serialVersionUID = 1L;

    public ApiException(String message) {
        super(message);
    }

    public ApiException(String message, Throwable cause) {
        super(message, cause);
    }
}

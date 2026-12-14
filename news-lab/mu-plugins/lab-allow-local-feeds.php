<?php
/**
 * Plugin Name: Lab, allow the local publisher stand-in
 * Description: WordPress refuses to fetch from a private address (an SSRF guard). The lab's publisher runs on the Docker host, so this lets the sites reach exactly that host and port and nothing else.
 */
add_filter('http_request_host_is_external', function ($external, $host, $url) {
    if ($host === 'host.docker.internal') {
        return true;
    }
    return $external;
}, 10, 3);

add_filter('http_allowed_safe_ports', function ($ports, $host, $url) {
    $ports[] = 8200;
    return $ports;
}, 10, 3);

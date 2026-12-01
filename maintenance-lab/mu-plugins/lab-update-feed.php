<?php
/**
 * Plugin Name: Lab update feed
 * Description: Offers updates for the lab-widget plugin from a feed file served by the hub, the way a vendor's private update server would. Lab only.
 *
 * The feed is feed/feed.json on the host. Changing the version in it changes what every managed site is offered, so a good release
 * and a bad release can be offered on purpose.
 */
if (!defined('ABSPATH')) {
    exit;
}

const LAB_FEED_URL = 'http://host.docker.internal:8093/lab-feed/feed.json';

// The lab serves the packages from a private address on a port WordPress does not treat as safe; allow exactly that host and port.
add_filter('http_request_host_is_external', function ($external, $host) {
    return $host === 'host.docker.internal' ? true : $external;
}, 10, 2);
add_filter('http_allowed_safe_ports', function ($ports) {
    $ports[] = 8093;
    return $ports;
});

function lab_feed_read() {
    $res = wp_remote_get(LAB_FEED_URL, ['timeout' => 5]);
    if (is_wp_error($res) || wp_remote_retrieve_response_code($res) !== 200) {
        return [];
    }
    $data = json_decode(wp_remote_retrieve_body($res), true);
    return is_array($data) ? $data : [];
}

// Applied on every read of the update list, so a changed feed shows up at once instead of after WordPress's twelve hour cache.
function lab_feed_apply($transient) {
    if (!is_object($transient)) {
        return $transient;
    }
    if (!function_exists('get_plugin_data')) {
        require_once ABSPATH . 'wp-admin/includes/plugin.php';
    }
    static $feed = null;
    if ($feed === null) {
        $feed = lab_feed_read();
    }
    foreach ($feed as $file => $offer) {
        if (!file_exists(WP_PLUGIN_DIR . '/' . $file)) {
            continue;
        }
        $current = get_plugin_data(WP_PLUGIN_DIR . '/' . $file)['Version'];
        if (version_compare($offer['version'], $current, '>')) {
            $transient->response[$file] = (object) [
                'id' => 'lab-feed/' . $file,
                'slug' => dirname($file),
                'plugin' => $file,
                'new_version' => $offer['version'],
                'package' => $offer['package'],
                'url' => 'http://host.docker.internal:8093/',
            ];
        } else {
            unset($transient->response[$file]);
        }
    }
    return $transient;
}
add_filter('site_transient_update_plugins', 'lab_feed_apply');
add_filter('pre_set_site_transient_update_plugins', 'lab_feed_apply');

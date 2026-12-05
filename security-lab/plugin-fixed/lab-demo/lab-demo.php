<?php
/**
 * Plugin Name: Lab Demo Directory
 * Description: LAB ONLY. The repaired version of the deliberately vulnerable item directory: prepared statements, escaping on output, a nonce and a capability check on every write, an allowlist for the setting key, and login hardening.
 * Version: 1.0.1
 * Author: security-lab
 */
// LIFESPAN: permanent
if (!defined('ABSPATH')) {
    exit;
}

// Hardening 1: the XML-RPC endpoint is not used by this site, so it refuses every request before WordPress answers it.
if (defined('XMLRPC_REQUEST') && XMLRPC_REQUEST) {
    status_header(403);
    exit;
}

function lab_demo_install() {
    global $wpdb;
    require_once ABSPATH . 'wp-admin/includes/upgrade.php';
    $charset = $wpdb->get_charset_collate();
    dbDelta("CREATE TABLE {$wpdb->prefix}lab_items (id bigint(20) unsigned NOT NULL AUTO_INCREMENT, name varchar(100) NOT NULL, price decimal(8,2) NOT NULL, internal_note varchar(200) NOT NULL, PRIMARY KEY (id)) $charset;");
    dbDelta("CREATE TABLE {$wpdb->prefix}lab_guestbook (id bigint(20) unsigned NOT NULL AUTO_INCREMENT, author varchar(100) NOT NULL, body text NOT NULL, PRIMARY KEY (id)) $charset;");
    if (!(int) $wpdb->get_var("SELECT COUNT(*) FROM {$wpdb->prefix}lab_items")) {
        $rows = array(
            array('Canvas tote bag', 12.50, 'supplier cost 5.10, contact: purchasing@example.test'),
            array('Enamel mug', 8.00, 'supplier cost 3.20, reorder at 40 units'),
            array('Notebook, A5', 6.25, 'supplier cost 2.05, do not discount below 5.00'),
        );
        foreach ($rows as $r) {
            $wpdb->insert("{$wpdb->prefix}lab_items", array('name' => $r[0], 'price' => $r[1], 'internal_note' => $r[2]));
        }
    }
}
register_activation_hook(__FILE__, 'lab_demo_install');

// Fix 1: the id becomes a whole number and goes in through a prepared statement.
function lab_demo_item() {
    global $wpdb;
    $id = isset($_GET['id']) ? absint($_GET['id']) : 0;
    $rows = $wpdb->get_results($wpdb->prepare("SELECT id, name, price FROM {$wpdb->prefix}lab_items WHERE id = %d", $id), ARRAY_A);
    wp_send_json($rows ? $rows : array());
}
add_action('wp_ajax_lab_item', 'lab_demo_item');
add_action('wp_ajax_nopriv_lab_item', 'lab_demo_item');

// Fix 2: the search term is cleaned on the way in and escaped on the way out.
function lab_demo_search_shortcode() {
    $q = isset($_GET['q']) ? sanitize_text_field(wp_unslash($_GET['q'])) : '';
    $out = '<form method="get"><input type="text" name="q" value="" placeholder="Search items"><button>Search</button></form>';
    if ($q !== '') {
        $out .= '<h2>Results for: ' . esc_html($q) . '</h2>';
    }
    return $out;
}
add_shortcode('lab_search', 'lab_demo_search_shortcode');

// Fix 3: the guestbook form carries a nonce, the text is cleaned before it is stored and escaped when it is shown.
function lab_demo_sign() {
    global $wpdb;
    check_admin_referer('lab_sign');
    $author = isset($_POST['author']) ? sanitize_text_field(wp_unslash($_POST['author'])) : '';
    $body = isset($_POST['body']) ? sanitize_textarea_field(wp_unslash($_POST['body'])) : '';
    if ($author !== '' && $body !== '') {
        $wpdb->insert("{$wpdb->prefix}lab_guestbook", array('author' => $author, 'body' => $body));
    }
    wp_safe_redirect(wp_get_referer() ? wp_get_referer() : home_url('/'));
    exit;
}
add_action('admin_post_nopriv_lab_sign', 'lab_demo_sign');
add_action('admin_post_lab_sign', 'lab_demo_sign');

function lab_demo_guestbook_shortcode() {
    global $wpdb;
    $out = '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '"><input type="hidden" name="action" value="lab_sign">'
        . wp_nonce_field('lab_sign', '_wpnonce', true, false)
        . '<input type="text" name="author" placeholder="Name"><textarea name="body" placeholder="Message"></textarea><button>Sign</button></form><ul class="lab-guestbook">';
    foreach ($wpdb->get_results("SELECT author, body FROM {$wpdb->prefix}lab_guestbook ORDER BY id DESC LIMIT 20") as $row) {
        $out .= '<li><strong>' . esc_html($row->author) . '</strong>: ' . esc_html($row->body) . '</li>';
    }
    return $out . '</ul>';
}
add_shortcode('lab_guestbook', 'lab_demo_guestbook_shortcode');

// Fix 4: only a signed in administrator can change the notice, with a valid nonce, and only the one option this route exists for.
function lab_demo_set() {
    if (!current_user_can('manage_options')) {
        wp_send_json_error(array('message' => 'forbidden'), 403);
    }
    if (!check_ajax_referer('lab_set', 'nonce', false)) {
        wp_send_json_error(array('message' => 'bad nonce'), 403);
    }
    $key = isset($_POST['key']) ? sanitize_key(wp_unslash($_POST['key'])) : '';
    if (!in_array($key, array('lab_notice'), true)) {
        wp_send_json_error(array('message' => 'unknown setting'), 400);
    }
    update_option($key, sanitize_text_field(wp_unslash(isset($_POST['value']) ? $_POST['value'] : '')));
    wp_send_json(array('saved' => $key));
}
add_action('wp_ajax_lab_set', 'lab_demo_set');

// Fix 5: the member list needs the right to list users.
function lab_demo_members() {
    $out = array();
    foreach (get_users() as $u) {
        $out[] = array('id' => $u->ID, 'login' => $u->user_login, 'email' => $u->user_email, 'roles' => $u->roles);
    }
    return $out;
}
function lab_demo_members_permission() {
    return current_user_can('list_users');
}
add_action('rest_api_init', function () {
    register_rest_route('lab/v1', '/members', array(
        'methods' => 'GET',
        'callback' => 'lab_demo_members',
        'permission_callback' => 'lab_demo_members_permission',
    ));
});

// Hardening 2: anonymous visitors cannot list users through the core REST route or through ?author=1.
function lab_demo_hide_user_routes($endpoints) {
    if (!is_user_logged_in()) {
        foreach (array('/wp/v2/users', '/wp/v2/users/(?P<id>[\d]+)') as $route) {
            unset($endpoints[$route]);
        }
    }
    return $endpoints;
}
add_filter('rest_endpoints', 'lab_demo_hide_user_routes');

function lab_demo_block_author_scan() {
    if (!is_admin() && !is_user_logged_in() && isset($_GET['author'])) {
        wp_safe_redirect(home_url('/'), 301);
        exit;
    }
}
add_action('init', 'lab_demo_block_author_scan');

// Hardening 3: response headers that tell the browser not to guess content types, not to be framed by another site, to send less referrer data and
// to keep the sensors off; and the PHP version header is removed. (A Content-Security-Policy is not set here: a policy that does not break the
// block editor needs its own testing.)
function lab_demo_security_headers() {
    return array(
        'X-Content-Type-Options' => 'nosniff',
        'X-Frame-Options' => 'SAMEORIGIN',
        'Referrer-Policy' => 'strict-origin-when-cross-origin',
        'Permissions-Policy' => 'geolocation=(), microphone=(), camera=()',
    );
}
function lab_demo_send_headers() {
    foreach (lab_demo_security_headers() as $name => $value) {
        header($name . ': ' . $value);
    }
    header_remove('X-Powered-By');
}
add_action('send_headers', 'lab_demo_send_headers');

// Hardening 4: five failed logins from one address lock that address out for fifteen minutes, and the error no longer says which half was wrong
// (the lockout message itself is left alone, so the person locked out can read it).
function lab_demo_lock_key() {
    return 'lab_fail_' . md5(isset($_SERVER['REMOTE_ADDR']) ? $_SERVER['REMOTE_ADDR'] : 'none');
}
function lab_demo_login_gate($user) {
    if ((int) get_transient(lab_demo_lock_key()) >= 5) {
        return new WP_Error('lab_locked', 'Too many failed logins. Try again in fifteen minutes.');
    }
    return $user;
}
add_filter('authenticate', 'lab_demo_login_gate', 30);
function lab_demo_login_failed() {
    set_transient(lab_demo_lock_key(), (int) get_transient(lab_demo_lock_key()) + 1, 15 * MINUTE_IN_SECONDS);
}
add_action('wp_login_failed', 'lab_demo_login_failed');
function lab_demo_generic_login_error($user) {
    if (is_wp_error($user) && in_array($user->get_error_code(), array('invalid_username', 'incorrect_password', 'invalid_email'), true)) {
        return new WP_Error('lab_login_failed', 'The username or password is not correct.');
    }
    return $user;
}
add_filter('authenticate', 'lab_demo_generic_login_error', 99);

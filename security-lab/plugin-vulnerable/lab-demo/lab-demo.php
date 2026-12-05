<?php
/**
 * Plugin Name: Lab Demo Directory
 * Description: LAB ONLY. A small item directory with a search page, a guestbook and a notice setting, written with five deliberate flaws so a security assessment has something to find. Never install it on a real site.
 * Version: 1.0.0
 * Author: security-lab
 */
// LIFESPAN: permanent
if (!defined('ABSPATH')) {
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

// FLAW 1 (A03 injection): the id is pasted into the query. Public, because the item card on the home page calls it without a login.
function lab_demo_item() {
    global $wpdb;
    $id = isset($_GET['id']) ? $_GET['id'] : '0';
    $rows = $wpdb->get_results("SELECT id, name, price FROM {$wpdb->prefix}lab_items WHERE id = " . $id, ARRAY_A);
    wp_send_json($rows ? $rows : array());
}
add_action('wp_ajax_lab_item', 'lab_demo_item');
add_action('wp_ajax_nopriv_lab_item', 'lab_demo_item');

// FLAW 2 (A03 reflected XSS): the search term is written back into the page as it arrived.
function lab_demo_search_shortcode() {
    $q = isset($_GET['q']) ? $_GET['q'] : '';
    $out = '<form method="get"><input type="text" name="q" value="" placeholder="Search items"><button>Search</button></form>';
    if ($q !== '') {
        $out .= '<h2>Results for: ' . $q . '</h2>';
    }
    return $out;
}
add_shortcode('lab_search', 'lab_demo_search_shortcode');

// FLAW 3 (A03 stored XSS): the guestbook saves the text as typed and prints it back as typed, for every visitor.
function lab_demo_sign() {
    global $wpdb;
    $wpdb->insert("{$wpdb->prefix}lab_guestbook", array('author' => $_POST['author'], 'body' => $_POST['body']));
    wp_redirect(wp_get_referer() ? wp_get_referer() : home_url('/'));
    exit;
}
add_action('admin_post_nopriv_lab_sign', 'lab_demo_sign');
add_action('admin_post_lab_sign', 'lab_demo_sign');

function lab_demo_guestbook_shortcode() {
    global $wpdb;
    $out = '<form method="post" action="' . admin_url('admin-post.php') . '"><input type="hidden" name="action" value="lab_sign">'
        . '<input type="text" name="author" placeholder="Name"><textarea name="body" placeholder="Message"></textarea><button>Sign</button></form><ul class="lab-guestbook">';
    foreach ($wpdb->get_results("SELECT author, body FROM {$wpdb->prefix}lab_guestbook ORDER BY id DESC LIMIT 20") as $row) {
        $out .= '<li><strong>' . $row->author . '</strong>: ' . $row->body . '</li>';
    }
    return $out . '</ul>';
}
add_shortcode('lab_guestbook', 'lab_demo_guestbook_shortcode');

// FLAW 4 (A01 broken access control): the notice setting route has no nonce check, no capability check and takes the option name from the request,
// so anyone can change any site option, including users_can_register and default_role.
function lab_demo_set() {
    update_option($_POST['key'], $_POST['value']);
    wp_send_json(array('saved' => $_POST['key']));
}
add_action('wp_ajax_nopriv_lab_set', 'lab_demo_set');
add_action('wp_ajax_lab_set', 'lab_demo_set');

// The member list route has no permission check either: it hands out logins and email addresses to anyone.
function lab_demo_members() {
    $out = array();
    foreach (get_users() as $u) {
        $out[] = array('id' => $u->ID, 'login' => $u->user_login, 'email' => $u->user_email, 'roles' => $u->roles);
    }
    return $out;
}
add_action('rest_api_init', function () {
    register_rest_route('lab/v1', '/members', array(
        'methods' => 'GET',
        'callback' => 'lab_demo_members',
        'permission_callback' => '__return_true',
    ));
});

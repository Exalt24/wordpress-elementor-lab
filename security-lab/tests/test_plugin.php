<?php
// LIFESPAN: permanent
// Runs the lab-demo plugin's handlers against stand-ins for the WordPress functions they call, and checks what they do with hostile input.
//   php security-lab/tests/test_plugin.php security-lab/plugin-fixed/lab-demo/lab-demo.php fixed
//   php security-lab/tests/test_plugin.php security-lab/plugin-vulnerable/lab-demo/lab-demo.php vulnerable
// In "vulnerable" mode every flaw must be reachable (this proves the test can tell the two plugins apart); in "fixed" mode none may be.

define('ABSPATH', __DIR__ . '/');
define('MINUTE_IN_SECONDS', 60);

$path = $argv[1] ?? '';
$mode = $argv[2] ?? '';
if (!is_file($path) || !in_array($mode, array('fixed', 'vulnerable'), true)) {
    fwrite(STDERR, "usage: test_plugin.php <plugin file> fixed|vulnerable\n");
    exit(2);
}
$fixed = ($mode === 'fixed');

class JsonSent extends Exception { public $payload; public $code_sent; }
class Redirected extends Exception {}
class Forbidden extends Exception {}
class WP_Error {
    public $code; public $message;
    public function __construct($code = '', $message = '') { $this->code = $code; $this->message = $message; }
    public function get_error_code() { return $this->code; }
}
function is_wp_error($x) { return $x instanceof WP_Error; }

$actions = array(); $filters = array(); $shortcodes = array(); $routes = array(); $activation = null;
$can = false; $nonce_ok = false; $logged_in = false; $options_written = array(); $transients = array();

function add_action($tag, $cb, $prio = 10, $args = 1) { global $actions; $actions[$tag][] = $cb; }
function add_filter($tag, $cb, $prio = 10, $args = 1) { global $filters; $filters[$tag][] = $cb; }
function add_shortcode($tag, $cb) { global $shortcodes; $shortcodes[$tag] = $cb; }
function register_activation_hook($file, $cb) { global $activation; $activation = $cb; }
function register_rest_route($ns, $route, $args) { global $routes; $routes[$ns . $route] = $args; }
function __return_true() { return true; }
function status_header($code) {}
function wp_send_json($data) { $e = new JsonSent(); $e->payload = $data; $e->code_sent = 200; throw $e; }
function wp_send_json_error($data = null, $code = 200) { $e = new JsonSent(); $e->payload = array('success' => false, 'data' => $data); $e->code_sent = $code; throw $e; }
function wp_redirect($url) { throw new Redirected(); }
function wp_safe_redirect($url, $status = 302) { throw new Redirected(); }
function wp_get_referer() { return false; }
function home_url($p = '/') { return 'http://lab.test' . $p; }
function admin_url($p = '') { return 'http://lab.test/wp-admin/' . $p; }
function esc_url($u) { return htmlspecialchars($u, ENT_QUOTES); }
function esc_html($t) { return htmlspecialchars($t, ENT_QUOTES); }
function absint($v) { return abs((int) $v); }
function wp_unslash($v) { return $v; }
function sanitize_text_field($v) { return trim(strip_tags($v)); }
function sanitize_textarea_field($v) { return trim(strip_tags($v)); }
function sanitize_key($v) { return preg_replace('/[^a-z0-9_\-]/', '', strtolower($v)); }
function wp_nonce_field($action, $name, $referer, $echo) { return '<input type="hidden" name="' . $name . '" value="n">'; }
function check_admin_referer($action) { global $nonce_ok; if (!$nonce_ok) { throw new Forbidden(); } return true; }
function check_ajax_referer($action, $arg, $die) { global $nonce_ok; return $nonce_ok; }
function current_user_can($cap) { global $can; return $can; }
function is_user_logged_in() { global $logged_in; return $logged_in; }
function is_admin() { return false; }
function update_option($k, $v) { global $options_written; $options_written[$k] = $v; return true; }
function get_users() { return array(); }
function get_transient($k) { global $transients; return $transients[$k] ?? false; }
function set_transient($k, $v, $t) { global $transients; $transients[$k] = $v; return true; }

class FakeDb {
    public $prefix = 'wp_'; public $last_query = ''; public $rows = array(); public $inserted = array();
    public function prepare($query, ...$args) {
        $i = 0;
        return preg_replace_callback('/%[ds]/', function ($m) use (&$i, $args) { $a = $args[$i++]; return $m[0] === '%d' ? (string) (int) $a : "'" . addslashes($a) . "'"; }, $query);
    }
    public function get_results($sql, $out = OBJECT) { $this->last_query = $sql; return $this->rows; }
    public function insert($table, $data) { $this->inserted[] = $data; return 1; }
    public function get_var($sql) { return 1; }
    public function get_charset_collate() { return ''; }
}
define('OBJECT', 'OBJECT'); define('ARRAY_A', 'ARRAY_A');
$wpdb = new FakeDb();

$fails = 0;
function t($name, $cond) { global $fails; echo ($cond ? 'PASS  ' : 'FAIL  ') . $name . "\n"; if (!$cond) { $fails++; } }

require $path;

function sent($fn) { try { $fn(); } catch (JsonSent $e) { return $e; } return null; }

// 1. SQL injection: hostile text in the id must not reach the query as text.
$_GET['id'] = '1 OR 1=1';
sent('lab_demo_item');
$reached = strpos($wpdb->last_query, 'OR 1=1') !== false;
t($fixed ? 'the item query does not carry injected text' : 'the item query carries injected text (the flaw is reachable)', $fixed ? !$reached : $reached);
$_GET['id'] = '2';
sent('lab_demo_item');
t('a normal id still reaches the query', strpos($wpdb->last_query, 'id = 2') !== false);
$_GET['id'] = "1' UNION SELECT user_pass FROM wp_users-- ";
sent('lab_demo_item');
t($fixed ? 'a UNION payload is reduced to a number' : 'a UNION payload reaches the query', $fixed ? strpos($wpdb->last_query, 'UNION') === false : strpos($wpdb->last_query, 'UNION') !== false);
unset($_GET['id']);
sent('lab_demo_item');
t('a missing id is treated as 0', strpos($wpdb->last_query, 'id = 0') !== false);

// 2. Reflected XSS in the search shortcode.
$_GET['q'] = '<script>alert(1)</script>';
$html = $shortcodes['lab_search']();
t($fixed ? 'the search term is escaped in the page' : 'the search term is written back as markup (the flaw is reachable)', $fixed ? strpos($html, '<script>') === false : strpos($html, '<script>') !== false);
$_GET['q'] = 'Tom & "Jerry"';
if ($fixed) {
    t('characters the sanitiser keeps are still escaped on output', strpos($shortcodes['lab_search'](), 'Tom &amp; &quot;Jerry&quot;') !== false);
}
$_GET['q'] = 'tote bag';
t('a plain search term is shown', strpos($shortcodes['lab_search'](), 'Results for: tote bag') !== false);
unset($_GET['q']);
t('no search term shows no results heading', strpos($shortcodes['lab_search'](), 'Results for') === false);

// 3. Stored XSS and the missing nonce in the guestbook.
$wpdb->rows = array((object) array('author' => '<i onmouseover=1>x</i>', 'body' => '<script>steal()</script>'));
$html = $shortcodes['lab_guestbook']();
t($fixed ? 'stored guestbook text is escaped when shown' : 'stored guestbook text is printed as markup (the flaw is reachable)', $fixed ? strpos($html, '<script>') === false && strpos($html, '<i onmouseover') === false : strpos($html, '<script>') !== false);
t($fixed ? 'the guestbook form carries a nonce field' : 'the guestbook form has no nonce field', $fixed ? strpos($html, '_wpnonce') !== false : strpos($html, '_wpnonce') === false);
$_POST = array('author' => 'Ann <b>the</b> visitor', 'body' => 'hi <img src=x onerror=1>');
$nonce_ok = true; $wpdb->inserted = array();
try { lab_demo_sign(); } catch (Redirected $e) {}
$stored = json_encode($wpdb->inserted);
t('a valid guestbook post is stored', count($wpdb->inserted) === 1);
t($fixed ? 'tags are removed before the guestbook text is stored' : 'tags are stored as typed (the flaw is reachable)', $fixed ? strpos($stored, '<') === false : strpos($stored, '<img') !== false);
if ($fixed) {
    t('the words around the tags are kept', ($wpdb->inserted[0]['author'] ?? '') === 'Ann the visitor' && ($wpdb->inserted[0]['body'] ?? '') === 'hi');
}
$nonce_ok = false; $wpdb->inserted = array();
$refused = false;
try { lab_demo_sign(); } catch (Forbidden $e) { $refused = true; } catch (Redirected $e) {}
t($fixed ? 'a guestbook post without a valid nonce is refused and stores nothing' : 'a guestbook post without a nonce is stored (the flaw is reachable)', $fixed ? ($refused && count($wpdb->inserted) === 0) : (!$refused && count($wpdb->inserted) === 1));
$_POST = array('author' => '', 'body' => '');
$nonce_ok = true; $wpdb->inserted = array();
try { lab_demo_sign(); } catch (Redirected $e) {}
if ($fixed) { t('an empty guestbook post stores nothing', count($wpdb->inserted) === 0); }

// 4. The notice setting route: who may call it, and which option it may write.
t($fixed ? 'no logged-out handler is registered for the setting route' : 'the setting route answers logged-out visitors (the flaw is reachable)', $fixed ? !isset($actions['wp_ajax_nopriv_lab_set']) : isset($actions['wp_ajax_nopriv_lab_set']));
$_POST = array('key' => 'users_can_register', 'value' => '1');
$can = false; $nonce_ok = false; $options_written = array();
$e = sent('lab_demo_set');
t($fixed ? 'a visitor without rights or a nonce changes no option' : 'a visitor changes any option (the flaw is reachable)', $fixed ? (count($options_written) === 0 && $e && $e->code_sent === 403) : isset($options_written['users_can_register']));
if ($fixed) {
    $can = true; $nonce_ok = false; $options_written = array();
    $e = sent('lab_demo_set');
    t('an administrator without a valid nonce changes no option', count($options_written) === 0 && $e && $e->code_sent === 403);
    $can = false; $nonce_ok = true; $options_written = array();
    $e = sent('lab_demo_set');
    t('a valid nonce without the capability changes no option', count($options_written) === 0 && $e && $e->code_sent === 403);
    $can = true; $nonce_ok = true; $options_written = array();
    $e = sent('lab_demo_set');
    t('an administrator with a nonce still cannot write users_can_register', count($options_written) === 0 && $e && $e->code_sent === 400);
    $_POST = array('key' => 'default_role', 'value' => 'administrator');
    sent('lab_demo_set');
    t('default_role cannot be written through the route', count($options_written) === 0);
    $_POST = array('key' => 'lab_notice', 'value' => '<b>Open Monday</b>');
    $e = sent('lab_demo_set');
    t('the one allowed option is written, cleaned', ($options_written['lab_notice'] ?? null) === 'Open Monday' && $e && $e->code_sent === 200);
}

// 5. The member list route.
foreach ($actions['rest_api_init'] as $cb) { $cb(); }
$perm = $routes['lab/v1/members']['permission_callback'] ?? null;
$can = false;
$open = $perm ? (bool) call_user_func($perm) : false;
t($fixed ? 'the member list route refuses a visitor' : 'the member list route is open to a visitor (the flaw is reachable)', $fixed ? !$open : $open);
if ($fixed) {
    $can = true;
    t('the member list route allows a user who can list users', (bool) call_user_func($perm));
}

// 6. Hardening that exists only in the repaired plugin.
if ($fixed) {
    $eps = array('/wp/v2/users' => 1, '/wp/v2/users/(?P<id>[\d]+)' => 1, '/wp/v2/posts' => 1);
    $logged_in = false;
    $out = lab_demo_hide_user_routes($eps);
    t('a visitor does not get the user routes, other routes stay', !isset($out['/wp/v2/users']) && !isset($out['/wp/v2/users/(?P<id>[\d]+)']) && isset($out['/wp/v2/posts']));
    $logged_in = true;
    t('a signed in user keeps the user routes', count(lab_demo_hide_user_routes($eps)) === 3);
    $_SERVER['REMOTE_ADDR'] = '203.0.113.9';
    $transients = array();
    $user = new stdClass();
    for ($i = 0; $i < 4; $i++) { lab_demo_login_failed(); }
    t('four failed logins do not lock the address', lab_demo_login_gate($user) === $user);
    lab_demo_login_failed();
    t('the fifth failed login locks the address', lab_demo_login_gate($user) instanceof WP_Error);
    $_SERVER['REMOTE_ADDR'] = '203.0.113.10';
    t('another address is not locked', lab_demo_login_gate($user) === $user);
    foreach (array('invalid_username', 'incorrect_password', 'invalid_email') as $code) {
        $g = lab_demo_generic_login_error(new WP_Error($code, 'Unknown username.'));
        t("the login error for $code does not say which half was wrong", $g instanceof WP_Error && $g->message === 'The username or password is not correct.' && $g->code === 'lab_login_failed');
    }
    $locked = new WP_Error('lab_locked', 'Too many failed logins.');
    t('the lockout message is left alone so it can be read', lab_demo_generic_login_error($locked) === $locked);
    t('a successful login passes through the error filter', lab_demo_generic_login_error($user) === $user);
    t('the lockout filter is registered after the core checks', isset($filters['authenticate']) && in_array('lab_demo_login_gate', $filters['authenticate'], true));
    t('the error filter is registered after the lockout filter', isset($filters['authenticate']) && in_array('lab_demo_generic_login_error', $filters['authenticate'], true));
    t('anonymous author scans are blocked by a hook on init', in_array('lab_demo_block_author_scan', $actions['init'] ?? array(), true));
    $h = lab_demo_security_headers();
    t('X-Content-Type-Options is nosniff', ($h['X-Content-Type-Options'] ?? '') === 'nosniff');
    t('X-Frame-Options is SAMEORIGIN', ($h['X-Frame-Options'] ?? '') === 'SAMEORIGIN');
    t('a Referrer-Policy is set', ($h['Referrer-Policy'] ?? '') === 'strict-origin-when-cross-origin');
    t('a Permissions-Policy turns the sensors off', strpos($h['Permissions-Policy'] ?? '', 'camera=()') !== false && strpos($h['Permissions-Policy'] ?? '', 'microphone=()') !== false);
    t('the headers are sent from the send_headers hook', in_array('lab_demo_send_headers', $actions['send_headers'] ?? array(), true));
} else {
    t('the vulnerable plugin has no login lockout', !function_exists('lab_demo_login_gate'));
    t('the vulnerable plugin leaves the user routes alone', !isset($filters['rest_endpoints']));
    t('the vulnerable plugin sends no security headers', !function_exists('lab_demo_security_headers'));
}

echo "\n" . ($fails ? $fails . " failed" : "all passed") . "\n";
exit($fails ? 1 : 0);

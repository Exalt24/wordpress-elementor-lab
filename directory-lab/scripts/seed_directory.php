<?php
/**
 * Seeds the directory lab: invented local businesses in Directorist, two shop owners, a WooCommerce product for the featured slot and the settings the lab needs.
 * Run it once on a fresh install:  wp eval-file /lab/seed_directory.php
 * Every business, name, phone number and address below is made up. The "owner's company" is Lakeshore Home Services, the listing the site owner wants pinned.
 */
if (!defined('ABSPATH')) {
    exit;
}

$type = get_term_by('slug', 'general', 'atbdp_listing_types');
if (!$type) {
    WP_CLI::error('Directorist has no General directory type yet.');
}

// settings: featured listings on, new listings published straight away, bank transfer for the paid slot
$opt = get_option('atbdp_option', []);
$opt['enable_featured_listing'] = 1;
$opt['order_listing_by']        = 'date';
$opt['search_order_listing_by'] = 'date';
update_option('atbdp_option', $opt);
update_option('woocommerce_bacs_settings', [
    'enabled' => 'yes', 'title' => 'Direct bank transfer', 'description' => 'Pay by bank transfer; the slot starts when the payment is received.',
    'account_details' => [['account_name' => 'Harbor Street Directory', 'account_number' => '000111222', 'bank_name' => 'Lab Bank', 'sort_code' => '', 'iban' => '', 'bic' => '']],
]);
update_option('woocommerce_cod_settings', ['enabled' => 'no']);
update_option('woocommerce_currency', 'USD');
update_option('woocommerce_enable_guest_checkout', 'no');
update_option('woocommerce_enable_signup_and_login_from_checkout', 'no');
update_option('woocommerce_calc_taxes', 'no');
update_option('woocommerce_cart_redirect_after_add', 'no');
update_option('woocommerce_coming_soon', 'no');
update_option('woocommerce_store_pages_only', 'no');
update_option('woocommerce_default_country', 'US:CA');
update_option('blogdescription', 'Local businesses on Harbor Street and around it (invented sample data)');
update_option('permalink_structure', '/%postname%/');
flush_rewrite_rules();

// the two shop owners
function dl_user(string $login, string $email, string $name): int
{
    $u = get_user_by('login', $login);
    if ($u) {
        return (int) $u->ID;
    }
    return (int) wp_insert_user(['user_login' => $login, 'user_pass' => $login . '-local-only', 'user_email' => $email, 'display_name' => $name, 'role' => 'customer']);
}
$owner = dl_user('lakeshore', 'owner@lakeshore.example.test', 'Lakeshore Home Services');
$bob   = dl_user('bobs', 'bob@bobs-plumbing.example.test', "Bob's Plumbing");

$cats = ['Plumbing', 'Electrical', 'Cleaning', 'Cafes and Bakeries', 'Dental and Health', 'Auto Repair', 'Legal and Accounting', 'Fitness'];
$locs = ['Harbor Street', 'Old Quarter', 'Eastgate'];
foreach ($cats as $c) {
    if (!term_exists($c, 'at_biz_dir-category')) {
        wp_insert_term($c, 'at_biz_dir-category');
    }
}
foreach ($locs as $l) {
    if (!term_exists($l, 'at_biz_dir-location')) {
        wp_insert_term($l, 'at_biz_dir-location');
    }
}

// name, category, location, short text, author, pinned
$rows = [
    ['Lakeshore Home Services', 'Plumbing', 'Harbor Street', 'Home repairs and cleaning for the street: a plumber on call, tidy visits and fixed prices.', $owner, 1],
    ['Bobs Plumbing', 'Plumbing', 'Old Quarter', 'Emergency plumber, drain cleaning, boiler repair, pipe repair and bathroom fitting. Plumber on call every day.', $bob, 0],
    ['Tidewater Plumbing and Drains', 'Plumbing', 'Eastgate', 'Plumber for leaks, blocked drains, water heaters and new pipework. Plumbing quotes the same day.', 0, 0],
    ['Anchor Pipe Works', 'Plumbing', 'Harbor Street', 'Plumbing repairs, pipe relining and plumber visits for shops and flats.', 0, 0],
    ['Copperline Plumbers', 'Plumbing', 'Old Quarter', 'Licensed plumber, gas and water, bathroom plumbing and kitchen plumbing.', 0, 0],
    ['Brightwire Electric', 'Electrical', 'Harbor Street', 'Electrician for rewiring, fuse boards, lighting and safety checks.', 0, 0],
    ['Sparkline Electricians', 'Electrical', 'Eastgate', 'Electrician for sockets, lighting, EV chargers and fault finding.', 0, 0],
    ['Voltage Street Services', 'Electrical', 'Old Quarter', 'Electrical repairs and testing for homes and small shops.', 0, 0],
    ['Northlight Wiring', 'Electrical', 'Eastgate', 'Wiring, garden lighting and smoke alarm fitting.', 0, 0],
    ['Spotless Crew', 'Cleaning', 'Harbor Street', 'Regular home cleaning, deep cleaning and move out cleans.', 0, 0],
    ['Fresh Start Cleaners', 'Cleaning', 'Old Quarter', 'Office cleaning, window cleaning and carpet cleaning.', 0, 0],
    ['Sunrise Maids', 'Cleaning', 'Eastgate', 'Weekly maid visits and end of tenancy cleaning.', 0, 0],
    ['Quayside Clean Co', 'Cleaning', 'Harbor Street', 'Shop and cafe cleaning before opening hours.', 0, 0],
    ['The Salt Loaf', 'Cafes and Bakeries', 'Harbor Street', 'Sourdough, pastries and filter coffee, open from seven.', 0, 0],
    ['Corner Cup Cafe', 'Cafes and Bakeries', 'Old Quarter', 'Breakfast, lunch and good coffee with seats outside.', 0, 0],
    ['Harbor Street Bakery', 'Cafes and Bakeries', 'Harbor Street', 'Bread baked on the street every morning, cakes to order.', 0, 0],
    ['Little Wren Cafe', 'Cafes and Bakeries', 'Eastgate', 'Vegetarian lunches, cakes and a quiet back room.', 0, 0],
    ['Marlow Dental', 'Dental and Health', 'Old Quarter', 'Family dentist, check ups, fillings and emergency appointments.', 0, 0],
    ['Eastgate Physio', 'Dental and Health', 'Eastgate', 'Physiotherapy for sport injuries and back pain.', 0, 0],
    ['Smile Harbor Clinic', 'Dental and Health', 'Harbor Street', 'Dentist for adults and children, whitening and braces.', 0, 0],
    ['Greenleaf Pharmacy', 'Dental and Health', 'Old Quarter', 'Pharmacy, repeat prescriptions and health advice.', 0, 0],
    ['Dockside Motors', 'Auto Repair', 'Eastgate', 'Car servicing, brakes, tyres and MOT preparation.', 0, 0],
    ['Quick Turn Garage', 'Auto Repair', 'Harbor Street', 'Repairs for all makes, clutch and exhaust work.', 0, 0],
    ['Old Quarter Tyres', 'Auto Repair', 'Old Quarter', 'Tyre fitting, balancing and puncture repair.', 0, 0],
    ['Bayview Auto Electrics', 'Auto Repair', 'Eastgate', 'Car electrics, batteries and diagnostics.', 0, 0],
    ['Hartley and Moss Solicitors', 'Legal and Accounting', 'Harbor Street', 'Solicitors for property, wills and small business contracts.', 0, 0],
    ['Ledgerwise Accountants', 'Legal and Accounting', 'Old Quarter', 'Bookkeeping, payroll and year end accounts for small firms.', 0, 0],
    ['Tally and Co', 'Legal and Accounting', 'Eastgate', 'Accountants for self employed and shops, tax returns.', 0, 0],
    ['Brook Legal Advice', 'Legal and Accounting', 'Harbor Street', 'Employment and tenancy advice, first call free.', 0, 0],
    ['Iron Shore Gym', 'Fitness', 'Eastgate', 'Weights, classes and a 6 am opening.', 0, 0],
    ['Harbor Yoga Room', 'Fitness', 'Harbor Street', 'Yoga and pilates in small groups.', 0, 0],
    ['Tidal Swim Club', 'Fitness', 'Old Quarter', 'Lane swimming and lessons for children.', 0, 0],
    ['Pulse Boxing Gym', 'Fitness', 'Old Quarter', 'Boxing fitness classes and one to one training.', 0, 0],
    ['Seaglass Cleaning', 'Cleaning', 'Old Quarter', 'Eco friendly home cleaning and ironing.', 0, 0],
    ['Ropewalk Electrical', 'Electrical', 'Harbor Street', 'Electrician for landlords, safety certificates and repairs.', 0, 0],
];

$made = 0;
foreach ($rows as $i => [$title, $cat, $loc, $text, $author, $pin]) {
    if (get_page_by_title($title, OBJECT, 'at_biz_dir')) {
        continue;
    }
    $id = wp_insert_post([
        'post_type' => 'at_biz_dir', 'post_status' => 'publish', 'post_title' => $title, 'post_content' => $text, 'post_excerpt' => $text,
        'post_author' => $author ?: 1, 'post_date' => gmdate('Y-m-d H:i:s', time() - ($pin ? 90 * 86400 : ($i + 1) * 3600)),
    ]);
    wp_set_object_terms($id, $cat, 'at_biz_dir-category');
    wp_set_object_terms($id, $loc, 'at_biz_dir-location');
    wp_set_object_terms($id, 'general', 'atbdp_listing_types');
    update_post_meta($id, '_directory_type', (int) $type->term_id);
    update_post_meta($id, '_listing_status', 'post_status');
    update_post_meta($id, '_never_expire', 1);
    update_post_meta($id, '_featured', $pin);
    update_post_meta($id, '_phone', '555-01' . str_pad((string) ($i + 10), 2, '0', STR_PAD_LEFT));
    update_post_meta($id, '_address', ($i + 11) . ' ' . $loc . ', Lab City');
    update_post_meta($id, '_dl_pinned', $pin);
    $made++;
}

// the featured slot product, one per listing, sold individually
$pid = (int) get_option('dl_featured_product_id', 0);
if (!$pid || !get_post($pid)) {
    $p = new WC_Product_Simple();
    $p->set_name('Featured listing, 30 days');
    $p->set_regular_price('25');
    $p->set_virtual(true);
    $p->set_sold_individually(true);
    $p->set_catalog_visibility('hidden');
    $p->set_status('publish');
    $pid = $p->save();
    update_option('dl_featured_product_id', $pid);
}
update_option('dl_featured_days', 30);

WP_CLI::success("listings made: $made, featured product: $pid, owner user: $owner, bob: $bob");

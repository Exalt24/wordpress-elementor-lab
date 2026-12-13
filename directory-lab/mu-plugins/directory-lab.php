<?php
/**
 * Plugin Name: Directory lab bridge
 * Description: Pins the owner's listing at the top of every Directorist result it matches, and sells a featured slot through a WooCommerce product.
 *
 * Directorist's own featured sorting already puts featured listings first. This file adds two things it does not do: a pinned listing that sorts above
 * the featured ones, and a way to pay for a featured slot with a normal WooCommerce order (Directorist's own pricing plans extension is a paid add-on).
 * The rules live in directory-lab/logic.php and are tested in plain PHP.
 */
if (!defined('ABSPATH')) {
    exit;
}

require_once __DIR__ . '/directory-lab/logic.php';

use function DirectoryLab\can_feature;
use function DirectoryLab\feature_active;
use function DirectoryLab\feature_until;
use function DirectoryLab\order_listing_ids;
use function DirectoryLab\pin_orderby;
use function DirectoryLab\status_action;

const DL_PRODUCT_OPTION = 'dl_featured_product_id';
const DL_DAYS_OPTION    = 'dl_featured_days';

function dl_product_id(): int
{
    return (int) get_option(DL_PRODUCT_OPTION, 0);
}

/** Pinned listings are the published ones carrying the _dl_pinned flag. */
function dl_pinned_ids(): array
{
    global $wpdb;
    $rows = $wpdb->get_col(
        "SELECT p.ID FROM {$wpdb->posts} p JOIN {$wpdb->postmeta} m ON m.post_id = p.ID AND m.meta_key = '_dl_pinned' AND m.meta_value = '1' "
        . "WHERE p.post_type = 'at_biz_dir' AND p.post_status = 'publish'"
    );
    return array_map('intval', $rows);
}

/** Pinned listings first in any Directorist listing or search query, below it the order Directorist already chose (featured first). */
add_filter('posts_orderby', function ($orderby, $query) {
    global $wpdb;
    if (is_admin() || !$query instanceof WP_Query || $query->get('post_type') !== 'at_biz_dir' || $query->is_singular()) {
        return $orderby;
    }
    return pin_orderby((string) $orderby, dl_pinned_ids(), $wpdb->posts);
}, 20, 2);

/** The buyer must own the listing; the listing id travels with the cart line and the order line. */
add_filter('woocommerce_add_to_cart_validation', function ($valid, $product_id) {
    if ((int) $product_id !== dl_product_id() || dl_product_id() === 0) {
        return $valid;
    }
    $listing_id = isset($_REQUEST['listing_id']) ? absint(wp_unslash($_REQUEST['listing_id'])) : 0;
    $post       = $listing_id ? get_post($listing_id) : null;
    $listing    = $post ? ['type' => $post->post_type, 'status' => $post->post_status, 'author' => (int) $post->post_author] : [];
    if (!$listing || !can_feature($listing, get_current_user_id())) {
        wc_add_notice('A featured slot can only be bought for a published listing you own.', 'error');
        return false;
    }
    return $valid;
}, 10, 2);

add_filter('woocommerce_add_cart_item_data', function ($data, $product_id) {
    if ((int) $product_id === dl_product_id() && dl_product_id() > 0 && isset($_REQUEST['listing_id'])) {
        $data['dl_listing_id'] = absint(wp_unslash($_REQUEST['listing_id']));
    }
    return $data;
}, 10, 2);

add_filter('woocommerce_get_item_data', function ($items, $cart_item) {
    if (!empty($cart_item['dl_listing_id'])) {
        $items[] = ['key' => 'Listing', 'value' => get_the_title((int) $cart_item['dl_listing_id'])];
    }
    return $items;
}, 10, 2);

add_filter('woocommerce_is_sold_individually', function ($single, $product) {
    return $single || ($product instanceof WC_Product && $product->get_id() === dl_product_id() && dl_product_id() > 0);
}, 10, 2);

add_action('woocommerce_checkout_create_order_line_item', function ($item, $cart_key, $values) {
    if (!empty($values['dl_listing_id'])) {
        $item->add_meta_data('_dl_listing_id', (int) $values['dl_listing_id'], true);
    }
}, 10, 3);

function dl_order_listing_ids(WC_Order $order): array
{
    $lines = [];
    foreach ($order->get_items() as $item) {
        $lines[] = ['product_id' => (int) $item->get_product_id(), 'listing_id' => $item->get_meta('_dl_listing_id')];
    }
    return order_listing_ids($lines, dl_product_id());
}

/** Paid (processing or completed) gives the slot, a cancel, refund or failure after payment takes it back. */
add_action('woocommerce_order_status_changed', function ($order_id, $from, $to, $order) {
    $action = status_action((string) $from, (string) $to);
    if ($action === 'none' || !$order instanceof WC_Order) {
        return;
    }
    foreach (dl_order_listing_ids($order) as $listing_id) {
        if ($action === 'feature') {
            update_post_meta($listing_id, '_featured', 1);
            update_post_meta($listing_id, '_dl_featured_until', feature_until(time(), get_option(DL_DAYS_OPTION, 30)));
            update_post_meta($listing_id, '_dl_featured_order', (int) $order_id);
        } else {
            update_post_meta($listing_id, '_featured', 0);
            delete_post_meta($listing_id, '_dl_featured_until');
        }
    }
}, 10, 4);

/** Daily: a bought slot whose end time has passed stops being featured. Listings featured by hand carry no end time and are left alone. */
function dl_expire_featured(): int
{
    $ids = get_posts([
        'post_type' => 'at_biz_dir', 'post_status' => 'publish', 'posts_per_page' => -1, 'fields' => 'ids', 'no_found_rows' => true,
        'meta_query' => [['key' => '_dl_featured_until', 'compare' => 'EXISTS']],
    ]);
    $ended = 0;
    foreach ($ids as $id) {
        if (!feature_active((int) get_post_meta($id, '_dl_featured_until', true), time())) {
            update_post_meta($id, '_featured', 0);
            delete_post_meta($id, '_dl_featured_until');
            $ended++;
        }
    }
    return $ended;
}
add_action('dl_expire_featured_listings', 'dl_expire_featured');
add_action('init', function () {
    if (!wp_next_scheduled('dl_expire_featured_listings')) {
        wp_schedule_event(time() + 3600, 'daily', 'dl_expire_featured_listings');
    }
});

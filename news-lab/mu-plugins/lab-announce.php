<?php
/**
 * Plugin Name: Lab, one promotion across the sites
 * Description: Helpers the lab's setup calls with wp eval-file. Builds one ad per placement whose link carries the site and the placement as tracking fields, and the banner image always comes from the one URL every site shares.
 */

// create or update the promotion ad and its placement on this site; returns ad id and placement id
function lab_set_promo(string $placement_type, string $title, string $link, string $banner_url): array
{
    $existing = get_posts(['post_type' => 'advanced_ads', 'post_status' => 'any', 'title' => $title, 'numberposts' => 1, 'fields' => 'ids']);
    $ad = $existing ? wp_advads_get_ad((int) $existing[0]) : wp_advads_create_new_ad('plain');
    $ad->set_title($title);
    $ad->set_content(sprintf('<a href="%s"><img src="%s" width="300" height="250" alt="Request a quote"></a>', esc_url($link), esc_url($banner_url)));
    $ad->set_status('publish');
    $ad->save();

    $found = get_posts(['post_type' => 'advanced_ads_plcmnt', 'post_status' => 'any', 'title' => $title, 'numberposts' => 1, 'fields' => 'ids']);
    $placement = $found ? wp_advads_get_placement((int) $found[0]) : wp_advads_create_new_placement($placement_type);
    $placement->set_title($title);
    $placement->set_item('ad_' . $ad->get_id());
    $placement->set_status('publish');
    $placement->save();
    return [$ad->get_id(), $placement->get_id()];
}

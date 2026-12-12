<?php
/**
 * Plugin Name: Staging Noindex
 * Description: On the staging copy only (RECIPE_LAB_STAGING is defined in its wp-config), every answer carries X-Robots-Tag: noindex, nofollow so a search engine never keeps the copy.
 * The WordPress setting "discourage search engines" is not used because it also switches the sitemap off, and the checks read the sitemap.
 */
add_action('send_headers', function () {
    if (defined('RECIPE_LAB_STAGING') && RECIPE_LAB_STAGING) {
        header('X-Robots-Tag: noindex, nofollow', true);
    }
});

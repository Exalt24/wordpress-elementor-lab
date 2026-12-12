<?php
/**
 * Recipe Child: the custom code a food blog's child theme usually carries.
 * Two pieces, each one a hook a theme switch would silently drop (GeneratePress itself loads the child stylesheet):
 *  1. an ad script in the head and ad slots after the second paragraph of every recipe (a stand-in for an ad network wrapper, loaded from this theme),
 *  2. the footer line.
 */

add_action('wp_head', function () {
    printf(
        "<script async src=\"%s\" data-ad-network=\"stand-in\"></script>\n",
        esc_url(get_stylesheet_directory_uri() . '/assets/ad-stand-in.js')
    );
}, 5);

add_filter('the_content', function ($content) {
    if (!is_singular('post') || !in_the_loop() || !is_main_query()) {
        return $content;
    }
    $parts = explode('</p>', $content);
    if (count($parts) < 3) {
        return $content;
    }
    $slot = '<div class="ad-slot" data-slot="content-1" aria-hidden="true"></div>';
    array_splice($parts, 2, 0, [$slot]);
    return implode('</p>', $parts);
});

add_filter('generate_copyright', function () {
    return '&copy; ' . esc_html(wp_date('Y')) . ' ' . esc_html(get_bloginfo('name')) . '. Recipes are tested twice before they are posted.';
});

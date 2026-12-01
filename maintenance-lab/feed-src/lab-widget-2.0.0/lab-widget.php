<?php
/**
 * Plugin Name: Lab Widget
 * Description: A small footer notice used to practise managed plugin updates. Lab only.
 * Version: 2.0.0
 */
if (!defined('ABSPATH')) {
    exit;
}

add_action('wp_footer', function () {
    echo '<p class="lab-widget">lab-widget 2.0.0 active</p>';
});

// 2.0.0 is the planted bad release: it calls a function that does not exist on the front end only, so wp-admin and the
// update itself succeed (MainWP can still talk to the site) while every public page returns the critical error screen.
add_action('template_redirect', function () {
    lab_widget_render_v2();
});

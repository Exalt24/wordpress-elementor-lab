<?php
/**
 * Plugin Name: Lab Widget
 * Description: A small footer notice used to practise managed plugin updates. Lab only.
 * Version: 1.1.0
 */
if (!defined('ABSPATH')) {
    exit;
}

add_action('wp_footer', function () {
    echo '<p class="lab-widget">lab-widget 1.1.0 active</p>';
});

// 1.1.0 adds a filter so a theme can change the notice; nothing else changes.
add_filter('lab_widget_text', function ($text) {
    return $text;
});

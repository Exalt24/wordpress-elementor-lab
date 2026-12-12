<?php
/**
 * Plugin Name: Recipe Schema
 * Description: Prints the Recipe structured data (JSON-LD) from the post's recipe meta on every single post. It lives outside the theme so a theme switch cannot lose it.
 */

add_action('wp_head', function () {
    if (!is_singular('post')) {
        return;
    }
    $id = get_queried_object_id();
    $recipe = get_post_meta($id, '_recipe_data', true);
    if (!is_array($recipe)) {
        return;
    }
    $data = [
        '@context' => 'https://schema.org',
        '@type' => 'Recipe',
        'name' => get_the_title($id),
        'image' => get_the_post_thumbnail_url($id, 'large') ?: '',
        'recipeIngredient' => $recipe['ingredients'],
        'recipeInstructions' => array_map(function ($step) {
            return ['@type' => 'HowToStep', 'text' => $step];
        }, $recipe['steps']),
        'totalTime' => $recipe['total_time'],
    ];
    echo '<script type="application/ld+json">' . wp_json_encode($data, JSON_UNESCAPED_SLASHES) . "</script>\n";
}, 6);

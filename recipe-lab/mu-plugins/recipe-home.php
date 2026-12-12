<?php
/**
 * Plugin Name: Recipe Home
 * Description: A homepage that shows recipes by category. The option recipe_home_layout picks it: "latest" leaves the theme's own blog homepage, "by_category" uses the category sections.
 * The code ships to live and staging together; only the option differs, and the option is what the launch step flips.
 */

function recipe_home_layout() {
    return get_option('recipe_home_layout', 'latest');
}

add_filter('template_include', function ($template) {
    if (!is_front_page() || recipe_home_layout() !== 'by_category') {
        return $template;
    }
    return __DIR__ . '/recipe-home/template.php';
}, 99);

add_filter('generate_sidebar_layout', function ($layout) {
    return (is_front_page() && recipe_home_layout() === 'by_category') ? 'no-sidebar' : $layout;
});

/** One query per category: the newest posts of each, most filled categories first. */
function recipe_home_sections($categories = 8, $per_category = 4) {
    $terms = get_terms(['taxonomy' => 'category', 'hide_empty' => true, 'orderby' => 'count', 'order' => 'DESC', 'number' => $categories, 'exclude' => [get_option('default_category')]]);
    $sections = [];
    foreach ($terms as $term) {
        $posts = get_posts(['category' => $term->term_id, 'numberposts' => $per_category, 'post_status' => 'publish', 'no_found_rows' => true]);
        if ($posts) {
            $sections[] = ['term' => $term, 'posts' => $posts];
        }
    }
    return $sections;
}

<?php
// LIFESPAN: permanent
// Run with: wp eval-file /seed/seed_content.php
// Makes the live food blog: 8 categories, 408 recipe posts (51 each) with a recipe card in the body, recipe meta for the structured data,
// a generated photo per category as the featured image, a primary menu of the categories, and the permalink structure /%postname%/.
require_once ABSPATH . 'wp-admin/includes/file.php';
require_once ABSPATH . 'wp-admin/includes/media.php';
require_once ABSPATH . 'wp-admin/includes/image.php';

$categories = [
    'Dinners' => ['Skillet Chicken', 'Beef Stew', 'Baked Salmon', 'Pork Chops', 'Turkey Meatballs', 'Lentil Curry', 'Stuffed Peppers', 'Shrimp Pasta', 'Sheet Pan Sausages', 'Mushroom Risotto'],
    'Breakfast' => ['Banana Pancakes', 'Veggie Omelet', 'Overnight Oats', 'French Toast', 'Breakfast Burrito', 'Granola Bowl', 'Shakshuka', 'Egg Muffins', 'Waffles', 'Hash Browns'],
    'Desserts' => ['Chocolate Cake', 'Lemon Tart', 'Apple Crumble', 'Rice Pudding', 'Brownies', 'Panna Cotta', 'Berry Cobbler', 'Cheesecake', 'Fudge', 'Peach Pie'],
    'Soups' => ['Tomato Soup', 'Chicken Noodle Soup', 'Split Pea Soup', 'Corn Chowder', 'Miso Soup', 'Pumpkin Soup', 'Minestrone', 'Onion Soup', 'Black Bean Soup', 'Clam Chowder'],
    'Salads' => ['Greek Salad', 'Caesar Salad', 'Quinoa Salad', 'Cucumber Salad', 'Pasta Salad', 'Coleslaw', 'Waldorf Salad', 'Potato Salad', 'Beet Salad', 'Caprese Salad'],
    'Baking' => ['Sourdough Loaf', 'Cinnamon Rolls', 'Banana Bread', 'Focaccia', 'Scones', 'Soda Bread', 'Pretzels', 'Biscuits', 'Brioche', 'Cornbread'],
    'Snacks' => ['Hummus', 'Guacamole', 'Popcorn Mix', 'Energy Bites', 'Stuffed Dates', 'Roasted Chickpeas', 'Cheese Crackers', 'Veggie Chips', 'Trail Mix', 'Deviled Eggs'],
    'Drinks' => ['Iced Latte', 'Lemonade', 'Hot Chocolate', 'Mango Smoothie', 'Mint Tea', 'Ginger Shot', 'Sangria Spritzer', 'Cold Brew', 'Chai', 'Berry Slush'],
];
$styles = ['Easy', 'Creamy', 'Smoky', 'Spicy'];
$colors = [[180, 69, 42], [211, 153, 54], [120, 70, 90], [90, 130, 80], [60, 110, 150], [160, 110, 60], [200, 90, 110], [70, 90, 120]];

wp_delete_post(1, true); // the default "Hello world!" post and sample page are not part of the blog
wp_delete_post(2, true);
update_option('blogname', 'Plain Plate Kitchen');
update_option('blogdescription', 'Tested family recipes');
update_option('permalink_structure', '/%postname%/');
update_option('recipe_home_layout', 'latest');
update_option('show_on_front', 'posts');
update_option('posts_per_page', 12);

function seed_photo($name, $rgb) {
    $w = 1200; $h = 800;
    $img = imagecreatetruecolor($w, $h);
    for ($y = 0; $y < $h; $y++) {
        $k = $y / $h;
        $c = imagecolorallocate($img, (int) ($rgb[0] * (1 - $k * 0.5) + 255 * $k * 0.3), (int) ($rgb[1] * (1 - $k * 0.5) + 255 * $k * 0.3), (int) ($rgb[2] * (1 - $k * 0.5) + 255 * $k * 0.3));
        imageline($img, 0, $y, $w, $y, $c);
    }
    $white = imagecolorallocate($img, 255, 255, 255);
    imagestring($img, 5, 40, 40, $name . ' (generated stand-in photo)', $white);
    $path = get_temp_dir() . 'recipe-' . sanitize_title($name) . '.jpg';
    imagejpeg($img, $path, 82);
    imagedestroy($img);
    return $path;
}

$term_ids = [];
$photo_ids = [];
$i = 0;
foreach ($categories as $name => $dishes) {
    $term = wp_insert_term($name, 'category');
    $term_ids[$name] = is_wp_error($term) ? get_term_by('name', $name, 'category')->term_id : $term['term_id'];
    $file = ['name' => sanitize_title($name) . '.jpg', 'tmp_name' => seed_photo($name, $colors[$i % count($colors)])];
    $photo_ids[$name] = media_handle_sideload($file, 0, $name . ' stand-in photo');
    $i++;
}

$count = 0;
foreach ($categories as $name => $dishes) {
    $n = 0;
    // 10 dishes x 4 styles = 40 titles, then the same list again "with Herbs": the first 51 are used
    $titles = [];
    foreach (['', ' with Herbs'] as $suffix) {
        foreach ($styles as $style) {
            foreach ($dishes as $dish) { $titles[] = [$style . ' ' . $dish . $suffix, $dish]; }
        }
    }
    foreach (array_slice($titles, 0, 51) as [$title, $dish]) {
        {
            $ingredients = ['2 tablespoons olive oil', '1 onion, chopped', '2 cloves garlic', 'salt and pepper to taste', 'the main ingredient for ' . strtolower($dish)];
            $steps = ['Heat the oil and soften the onion.', 'Add the garlic and the main ingredient and cook through.', 'Season, taste and serve warm.'];
            $card = '<div class="recipe-card" data-recipe="yes"><h2>' . esc_html($title) . ' recipe card</h2><h3>Ingredients</h3><ul class="recipe-ingredients">';
            foreach ($ingredients as $line) { $card .= '<li>' . esc_html($line) . '</li>'; }
            $card .= '</ul><h3>Method</h3><ol class="recipe-steps">';
            foreach ($steps as $s) { $card .= '<li>' . esc_html($s) . '</li>'; }
            $card .= '</ol></div>';
            $body = '<p>This is the ' . esc_html(strtolower($title)) . ' we make most weeks.</p><p>It takes thirty minutes and one pan.</p><p>Read the notes below the card before you start.</p>' . $card . '<p>Leftovers keep for three days in the fridge.</p>';
            $id = wp_insert_post(['post_title' => $title, 'post_name' => sanitize_title($title), 'post_content' => $body, 'post_status' => 'publish', 'post_category' => [$term_ids[$name]], 'post_date' => gmdate('Y-m-d H:i:s', time() - ($count * 3600))]);
            if (is_wp_error($id) || !$id) { continue; }
            set_post_thumbnail($id, $photo_ids[$name]);
            update_post_meta($id, '_recipe_data', ['ingredients' => $ingredients, 'steps' => $steps, 'total_time' => 'PT30M']);
            $count++;
            $n++;
        }
    }
}

$menu_id = wp_create_nav_menu('Primary');
foreach ($term_ids as $name => $tid) {
    wp_update_nav_menu_item($menu_id, 0, ['menu-item-title' => $name, 'menu-item-object' => 'category', 'menu-item-object-id' => $tid, 'menu-item-type' => 'taxonomy', 'menu-item-status' => 'publish']);
}
$locations = get_theme_mod('nav_menu_locations', []);
$locations['primary'] = $menu_id;
set_theme_mod('nav_menu_locations', $locations);

flush_rewrite_rules();
echo "seeded $count posts in " . count($categories) . " categories\n";

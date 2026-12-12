<?php
/** Homepage template: recipes by category. Loaded by recipe-home.php through template_include. */
get_header();
$sections = recipe_home_sections();
?>
<div id="primary" class="content-area">
  <main id="main" class="site-main recipe-home">
    <h1 class="screen-reader-text"><?php echo esc_html(get_bloginfo('name')); ?></h1>
    <?php foreach ($sections as $i => $section) : $term = $section['term']; ?>
      <section class="recipe-category-section" data-category="<?php echo esc_attr($term->slug); ?>">
        <h2><a href="<?php echo esc_url(get_category_link($term)); ?>"><?php echo esc_html($term->name); ?></a></h2>
        <div class="recipe-grid">
          <?php foreach ($section['posts'] as $j => $post) : ?>
            <article class="recipe-tile">
              <a href="<?php echo esc_url(get_permalink($post)); ?>">
                <?php
                // the first picture on the page is the likely largest one: load it first, every other picture waits until it is near the screen
                $first = ($i === 0 && $j === 0);
                echo get_the_post_thumbnail($post, 'medium_large', $first
                    ? ['loading' => 'eager', 'fetchpriority' => 'high']
                    : ['loading' => 'lazy']);
                ?>
                <h3><?php echo esc_html(get_the_title($post)); ?></h3>
              </a>
            </article>
          <?php endforeach; ?>
        </div>
      </section>
      <?php if ($i % 2 === 1) : ?>
        <div class="ad-slot" data-slot="home-<?php echo (int) $i; ?>" aria-hidden="true"></div>
      <?php endif; ?>
    <?php endforeach; ?>
  </main>
</div>
<?php get_footer(); ?>

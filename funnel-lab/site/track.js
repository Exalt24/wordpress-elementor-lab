// GA4 and Microsoft Clarity for the live funnel, with the landing page version sent along so both tools can be split by it.
// The version comes from the script tag on the two landing pages, and from ?v= on the thank-you page that /api/lead redirects to.
(function () {
  var GA_ID = 'G-K053D0W44V';
  var CLARITY_ID = 'zxfjpxseju';
  var variant = (document.currentScript && document.currentScript.dataset.variant) || new URLSearchParams(location.search).get('v');
  if (variant !== 'a' && variant !== 'b') variant = '';

  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }
  var ga = document.createElement('script');
  ga.async = true;
  ga.src = 'https://www.googletagmanager.com/gtag/js?id=' + GA_ID;
  document.head.appendChild(ga);
  gtag('js', new Date());
  if (variant) gtag('set', 'user_properties', { page_variant: variant });
  gtag('config', GA_ID, variant ? { page_variant: variant } : {});
  if (variant) gtag('event', location.pathname.indexOf('/thank-you') === 0 ? 'generate_lead' : 'variant_view', { page_variant: variant });

  window.clarity = window.clarity || function () { (window.clarity.q = window.clarity.q || []).push(arguments); };
  var tag = document.createElement('script');
  tag.async = true;
  tag.src = 'https://www.clarity.ms/tag/' + CLARITY_ID;
  document.head.appendChild(tag);
  if (variant) window.clarity('set', 'page_variant', variant);
})();

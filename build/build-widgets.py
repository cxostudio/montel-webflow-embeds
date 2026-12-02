# Builds the component widgets: dist/montel-widgets.min.js (loader) and dist/widgets/<name>.min.{js,css}.
# Each widget = a mount into the host element (the element carrying data-mtl-widget) + the existing animation module.
# The animation modules in src/ are reused as they are; only their page-specific lookups are pointed at the host.
# The per-page bundles (build.sh) are not touched.
import json, os, re, subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ESBUILD = os.environ.get('ESBUILD', '/tmp/esb/node_modules/.bin/esbuild')
OUT = os.path.join(ROOT, 'dist', 'widgets')


def rd(p):
    return open(os.path.join(ROOT, p), encoding='utf-8').read()


def must_replace(text, old, new, label):
    if old not in text:
        raise SystemExit('build-widgets: "%s" not found in %s' % (old, label))
    return text.replace(old, new)


def embed_html(path):
    html = rd(path)
    html = re.sub(r'<!--.*?-->', '', html, flags=re.S)
    html = re.sub(r'>\s+<', '><', html).strip()
    return html.replace('"assets/', '"@ASSETS@')


def data_mount_html(index):
    js = rd('src/data-page/mount.js')
    found = re.findall(r'wrap\.innerHTML = ("(?:[^"\\]|\\.)*");', js)
    return json.loads(found[index])


# ---------- mount templates ----------
RATIO = """
    var img = box.querySelector('img');
    var w = img && (+img.getAttribute('width') || img.naturalWidth), h = img && (+img.getAttribute('height') || img.naturalHeight);
    if (!(w && h) && img) { var r = img.getBoundingClientRect(); w = r.width; h = r.height; }
    if (w && h) wrap.style.setProperty('--mtl-hero-ar', w + ' / ' + h);"""


def mount_fn(attr, cls, wrap_cls, html, js_flag=True, ratio=True):
    return """function (box, base) {
    if (box.querySelector('[%(attr)s]')) return;%(flag)s
    var wrap = document.createElement('div');
    wrap.className = '%(wrap)s';
    wrap.innerHTML = %(html)s.replace(/@ASSETS@/g, base);%(ratio)s
    box.classList.add('%(cls)s');
    box.appendChild(wrap);
  }""" % {'attr': attr, 'cls': cls, 'wrap': wrap_cls, 'html': json.dumps(html),
          'flag': "\n    document.documentElement.classList.add('mtl-js');" if js_flag else '',
          'ratio': RATIO if ratio else ''}


def home_mount():
    slides = [embed_html('src/home-page/embed-%s.html' % s) for s in ['trade', 'forecast', 'assets', 'ppa', 'advice']]
    return """function (box, base) {
    if (box.querySelector('[data-mtl-slide]')) return;
    var html = %s;
    var imgs = [].slice.call(box.querySelectorAll(':scope > img'));
    if (imgs.length !== html.length) throw new Error('home-slides expects ' + html.length + ' tab images, found ' + imgs.length);
    document.documentElement.classList.add('mtl-js');
    var wraps = imgs.map(function (img, i) {
      var w = document.createElement('div');
      w.className = 'mtl-tab-slide';
      w.innerHTML = html[i].replace(/@ASSETS@/g, base).replace(/loading="eager"/g, i ? 'loading="lazy"' : 'loading="eager" fetchpriority="high"');
      box.appendChild(w);
      return w;
    });
    function sync() { var any = imgs.some(function (img) { return img.classList.contains('active'); }); imgs.forEach(function (img, i) { var on = any ? img.classList.contains('active') : i === 0; wraps[i].style.display = on ? 'block' : 'none'; wraps[i].classList.toggle('active', on); }); }
    wraps.forEach(function (w) {
      var r = w.querySelector('[data-mtl-crop]'); if (!r) return;
      var c = r.getAttribute('data-mtl-crop').split(',').map(Number);
      [].slice.call(r.querySelectorAll('.mtl-layer')).forEach(function (l) {
        var x = parseFloat(l.style.left), y = parseFloat(l.style.top), lw = parseFloat(l.style.width), lh = parseFloat(l.style.height);
        var ix = Math.max(0, Math.min(x + lw, c[0] + c[2]) - Math.max(x, c[0])), iy = Math.max(0, Math.min(y + lh, c[1] + c[3]) - Math.max(y, c[1]));
        if (ix * iy < .8 * lw * lh) l.classList.add('mtl-off');
      });
    });
    box.classList.add('has-mtl-slides');
    sync();
    var mo = new MutationObserver(sync);
    imgs.forEach(function (img) { mo.observe(img, { attributes: true, attributeFilter: ['class'] }); });
    function warm() { setTimeout(function () { [].slice.call(box.querySelectorAll('.mtl-tab-slide img[loading="lazy"]')).forEach(function (im) { im.loading = 'eager'; }); }, 1200); }
    if (document.readyState === 'complete') warm(); else window.addEventListener('load', warm);
  }""" % json.dumps(slides)


# ---------- module sources pointed at the host ----------
def self_mounting(path, selector):
    return must_replace(rd(path), "document.querySelector('%s')" % selector, '(window.MTLW && window.MTLW.current)', path)


def signal_source():
    s = rd('src/shared/data-visual.js')
    s = must_replace(s, "document.getElementById('visual') || document.querySelector('.data__aniimation')", '(window.MTLW && window.MTLW.current)', 'data-visual')
    s = must_replace(s, "var nativeRaf = window.requestAnimationFrame.bind(window);\n  window.requestAnimationFrame = function (cb) {",
                     "var nativeRaf = window.__mtlNativeRaf || (window.__mtlNativeRaf = window.requestAnimationFrame.bind(window));\n  if (!window.__mtlRafPatched) window.__mtlRafPatched = window.requestAnimationFrame = function (cb) {", 'data-visual raf')
    s = must_replace(s, "document.getElementById('stripeCanvas')", "host.querySelector('canvas:not(.mtl-signal)')", 'data-visual stripe')
    s = must_replace(s, "document.querySelectorAll('.data__grid h3')", "(host.closest('section') || document).querySelectorAll('.data__grid h3')", 'data-visual markers')
    return s


def scope_css(css, pairs):
    for old, new in pairs:
        css = css.replace(old, new)
    return css


def data_hero_css():
    css = rd('src/data-page/page.css').split('/* explore by country')[0]
    css = css.replace('.page_hero__img_container .page_hero__img', '.page_hero__img_container[data-mtl-widget~="hero-data"] .page_hero__img')
    return css.replace('.mtl-hero-mount', '.has-mtl-map > .mtl-hero-mount')


def data_part(marker_start, marker_end=None):
    css = rd('src/data-page/page.css')
    part = css.split(marker_start)[1]
    if marker_end:
        part = part.split(marker_end)[0]
    return marker_start + part


HERO_CSS = rd('src/shared/hero.css').replace('.mtl-hero-mount', '.has-mtl-hero > .mtl-hero-mount')

WIDGETS = {
    # hero visuals (Page hero > Hero visual)
    'hero-forecast': dict(assets='analytics', mount=mount_fn('data-mtl-fa', 'has-mtl-hero', 'mtl-hero-mount', embed_html('src/analytics-page/embed.html')),
                          run=['src/analytics-page/montel-fa.js'], css=['src/analytics-page/montel-fa.css'], css_extra=HERO_CSS),
    'hero-risk': dict(assets='risk', mount=mount_fn('data-mtl-risk', 'has-mtl-hero', 'mtl-hero-mount', embed_html('src/risk-page/embed.html')),
                      run=['src/risk-page/montel-risk.js'], css=['src/risk-page/montel-risk.css'], css_extra=HERO_CSS),
    'hero-news': dict(assets='news', mount=mount_fn('data-mtl-news', 'has-mtl-hero', 'mtl-hero-mount', embed_html('src/news-page/embed.html')),
                      run=['src/news-page/montel-news.js'], css=['src/news-page/montel-news.css'], css_extra=HERO_CSS),
    'hero-data': dict(assets='data', mount=mount_fn('data-mtl-map', 'has-mtl-map', 'mtl-hero-mount', data_mount_html(0), js_flag=False),
                      run=['src/shared/montel-map-data.js', 'src/shared/montel-map-borders.js', 'src/data-page/montel-map.js'],
                      css=['src/data-page/montel-map.css'], css_extra=data_hero_css()),
    'home-slides': dict(assets='home', mount=home_mount(),
                        run=['src/home-page/montel-motion-core.js', 'src/home-page/slide-trade.js', 'src/home-page/slide-forecast.js',
                             'src/home-page/slide-assets.js', 'src/home-page/slide-ppa.js', 'src/home-page/slide-advice.js'],
                        css=['src/home-page/montel-motion-core.css', 'src/home-page/slide-trade.css', 'src/home-page/slide-forecast.css',
                             'src/home-page/slide-assets.css', 'src/home-page/slide-ppa.css', 'src/home-page/slide-advice.css', 'src/home-page/page.css']),
    # section visuals ("Where you work" image column, news map, coverage map, stats band)
    'work-workflow': dict(per_host=True, run_src=self_mounting('src/analytics-page/montel-workflow.js', '.analytics_work__right'),
                          css=['src/analytics-page/montel-workflow.css'],
                          css_scope=[('.analytics_work__right .analytics_work__img', '.analytics_work__right[data-mtl-widget~="work-workflow"] .analytics_work__img')]),
    'work-forward': dict(per_host=True, run_src=self_mounting('src/risk-page/montel-forward.js', '.analytics_work__right'),
                         css=['src/risk-page/montel-forward.css'],
                         css_scope=[('.analytics_work__right .analytics_work__img', '.analytics_work__right[data-mtl-widget~="work-forward"] .analytics_work__img')]),
    'work-catalogue': dict(mount=mount_fn('data-mtl-catalogue', 'has-mtl-cat', 'mtl-cat-mount', data_mount_html(1), ratio=False),
                           run=['src/data-page/montel-catalogue.js'], css=['src/data-page/montel-catalogue.css'],
                           css_extra=data_part('/* "Where you work"').replace('.analytics_work__right .analytics_work__img', '.analytics_work__right[data-mtl-widget~="work-catalogue"] .analytics_work__img')),
    'news-map': dict(per_host=True, run_src=rd('src/shared/montel-map-data.js') + '\n' + self_mounting('src/news-page/montel-newsmap.js', '.curated__datasheet.is-dark-map .curated__datasheet__media'),
                     css=['src/news-page/montel-newsmap.css'],
                     css_scope=[('.curated__datasheet.is-dark-map .curated__datasheet__media .curated__datasheet__img', '.curated__datasheet__media[data-mtl-widget~="news-map"] .curated__datasheet__img')]),
    'coverage-map': dict(run=['src/shared/montel-map-data.js', 'src/shared/montel-map-borders.js', 'src/data-page/montel-coverage-map.js'],
                         css=['src/data-page/montel-coverage-map.css'], css_extra=data_part('/* explore by country', '/* "Where you work"')),
    'signal': dict(per_host=True, run_src=signal_source(), css=['src/shared/data-visual.css'],
                   css_extra='.data__aniimation.mtl-w-done canvas:not(.mtl-signal){display:none}'),
}


def esbuild(src, loader):
    return subprocess.run([ESBUILD, '--minify', '--loader=' + loader], input=src.encode('utf-8'), capture_output=True, check=True).stdout


def main():
    os.makedirs(OUT, exist_ok=True)
    loader = esbuild(rd('src/widgets/loader.js'), 'js')
    open(os.path.join(ROOT, 'dist', 'montel-widgets.min.js'), 'wb').write(loader)
    print('montel-widgets.min.js', len(loader))
    for name, w in WIDGETS.items():
        run_src = w.get('run_src') or '\n'.join(rd(p) for p in w.get('run', []))
        parts = ["(function () {\n  'use strict';\n  if (!window.MTLW) return;\n  window.MTLW.define(%s, {" % json.dumps(name)]
        if w.get('assets'):
            parts.append('  assets: %s,' % json.dumps(w['assets']))
        if w.get('per_host'):
            parts.append('  perHost: true,')
        if w.get('mount'):
            parts.append('  mount: ' + w['mount'] + ',')
        parts.append('  run: function (host, base) {\n' + run_src + '\n  }')
        parts.append('  });\n})();')
        js = esbuild('\n'.join(parts), 'js')
        css = '\n'.join(rd(p) for p in w.get('css', []))
        css = scope_css(css, w.get('css_scope', [])) + '\n' + w.get('css_extra', '')
        css = esbuild(css, 'css')
        open(os.path.join(OUT, name + '.min.js'), 'wb').write(js)
        open(os.path.join(OUT, name + '.min.css'), 'wb').write(css)
        print('%-14s js %6d  css %6d' % (name, len(js), len(css)))


if __name__ == '__main__':
    main()

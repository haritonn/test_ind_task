"""Small LOCAL UI contract, not an imodern clone and not evidence of live site correctness.

Selectors mirror public DOM observed on imodern.ru. Private profile/order markup is a
provisional adapter contract until a dedicated live account is supplied. No external
assets, mail, SMS, payments or shop requests are used.
"""
import html
import json
import secrets
import threading
from contextlib import contextmanager
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from core.models import Account, Recipient


def esc(value):
    return html.escape(str(value), quote=True)


class ContractSite:
    def __init__(self, data):
        self.data = data
        self.account = Account('u1@contract.example', secrets.token_urlsafe(24), 'Контрактный покупатель')
        self.recipient = Recipient('Контрактный покупатель', '+79000000001', 'u1@contract.example')
        self.sessions = {}
        self.user_cart = 0
        self.orders = {}
        self.lock = threading.RLock()
        self.server = None

    def session(self, handler):
        cookies = SimpleCookie(handler.headers.get('Cookie', ''))
        sid = cookies['contract_session'].value if 'contract_session' in cookies else ''
        if sid not in self.sessions:
            sid = secrets.token_hex(24)
            self.sessions[sid] = {'user': False, 'cart': 0, 'recipient': None, 'draft': None}
        return sid, self.sessions[sid]

    def quantity(self, state):
        return self.user_cart if state['user'] else state['cart']

    def set_quantity(self, state, qty):
        if state['user']:
            self.user_cart = qty
        else:
            state['cart'] = qty

    @staticmethod
    def js_fetch(path, fields, then='location.reload()'):
        return f"fetch('{path}',{{method:'POST',body:new URLSearchParams({fields})}}).then(()=>{{{then}}})"

    def shell(self, content):
        return ('<!doctype html><html lang="ru"><meta charset="utf-8">'
                '<title>LOCAL CONTRACT — NOT LIVE IMODERN</title><style>'
                'body{font:16px sans-serif;max-width:1100px;margin:20px auto} '
                'input,button,.butn{padding:10px;margin:5px} .itemAdd{background:#dfd;padding:12px} '
                'label,.basket-sum,.basket-discount{display:block;margin:12px} '
                '.basket-item{border:1px solid #ccc;padding:16px} '
                '.product-collection__amount-inc,.cart-action,.order-next,.addToCart{cursor:pointer} '
                '</style><header><strong>LOCAL CONTRACT / не рабочий магазин</strong>'
                '<form class="header-search" action="/search/">'
                '<input name="q" type="search"><button type="submit">Поиск</button></form></header>'
                '<main>' + content + '</main></html>')

    def auth_form(self, error=''):
        return ('<h1>АВТОРИЗАЦИЯ</h1>' + (f'<p class="login__error">{error}</p>' if error else '') +
                '<form name="form_auth" action="/personal/profile/" method="post">'
                '<input type="hidden" name="AUTH_FORM" value="Y">'
                '<input type="hidden" name="TYPE" value="AUTH">'
                '<input required name="USER_LOGIN" placeholder="E-mail">'
                '<input required type="password" name="USER_PASSWORD" placeholder="Пароль">'
                '<input type="submit" name="Login" value="Вход"></form>')

    def basket(self, qty, stage='cart'):
        p = self.data.product
        if not qty:
            return '<div class="cart-clear"><div class="ccart-title">Ваша корзина пустая</div></div>'
        decrease = self.js_fetch('/local/ajax/a_new_cart2.php', "{op:'delete'}")
        controls = '' if stage != 'cart' else (
            f'<button data-delete onclick="{esc(decrease)}">Удалить</button>')
        return (f'<div class="basket-item" data-product="{p.product_id}">'
                f'<div class="basket-name"><a href="{p.path}">{esc(p.name)}</a></div>'
                f'<div class="bitem-characters">{esc(p.description)}</div>'
                f'<div class="item-count">{qty}</div><div class="price-current">'
                f'{p.unit_price * qty:.2f} ₽</div>{controls}</div>')

    def totals(self, qty, stage='cart'):
        total_key = 'data-itogo' if stage == 'cart' else 'data-bitogo'
        amount = self.data.product.unit_price * qty
        return (f'<div class="basket-list"><div data-bsum><div class="number">{amount:.2f} ₽</div></div>'
                f'<div {total_key}><div class="number">{amount:.2f} ₽</div></div></div>')

    def render(self, path, query, state):
        p = self.data.product
        qty = self.quantity(state)
        if path == '/auth/' or (path.startswith('/personal/') and not state['user']):
            return self.auth_form()
        if path == '/personal/profile/':
            return (f'<h1>Мой профиль</h1><input name="EMAIL" value="{esc(self.account.email)}">'
                    f'<input name="NAME" value="{esc(self.account.name)}">')
        if path == '/personal/orders/':
            return '<h1>Мои заказы</h1>' + ''.join(
                f'<a href="/order/?ORDER_ID={n}">Заказ №{n}</a>' for n in self.orders)
        if path == '/search/':
            q = query.get('q', [''])[0]
            if q.casefold() not in p.name.casefold():
                return '<h1>Поиск</h1><p>Ничего не найдено</p>'
            return ('<h1>Поиск</h1><div class="catalog-item"><div class="catalog-item__name">'
                    f'<a href="{p.path}">{esc(p.name)}</a></div>'
                    f'<meta itemprop="price" content="{p.unit_price}"></div>')
        if path == p.path:
            return (f'<h1>{esc(p.name.upper())}</h1>Уникальный код товара: {p.product_id}'
                    f'<p>{esc(p.description)}</p><div class="js-sticky-prices">'
                    '<div class="catalog-element__title"><div itemprop="name">'
                    f'{esc(p.name)}</div></div><div class="catalog-element__stock">На нашем складе</div>'
                    f'<div class="product__cost">{p.unit_price:.2f} руб.</div>'
                    '<meta itemprop="priceCurrency" content="RUB">'
                    '<div class="product-collection__amount">1</div>'
                    '<button class="product-collection__amount-inc" onclick="'
                    'document.querySelector(\'.product-collection__amount\').textContent=++window.qty">'
                    '+</button></div>'
                    f'<button class="addToCart" data-id="{p.product_id}" onclick="'
                    + esc(self.js_fetch('/local/ajax/a_new_cart2.php', "{op:'add',count:window.qty}",
                        "document.querySelector('.itemAdd').textContent='Товар добавлен'")) + '">'
                    'Добавить в корзину</button><div class="itemAdd"></div><script>window.qty=1</script>')
        if path == '/cart/':
            if not qty:
                return self.basket(0)
            return ('<div class="order-page"><div class="basket-items">' + self.basket(qty) +
                    '</div><div class="basket-checkout">' + self.totals(qty) +
                    '<div class="cart-action" onclick="location.href=\'/order/\'">'
                    '<button>Оформить заказ</button></div></div></div>')
        if path == '/order/':
            number = query.get('ORDER_ID', [''])[0]
            saved = self.orders.get(number)
            recipient = saved['recipient'] if saved else state['recipient']
            qty = saved['quantity'] if saved else qty
            recipient = recipient or {'name': '', 'phone': '', 'email': '', 'comment': ''}
            n = number if saved else (state['draft'] or '')
            fields = ''.join(f'<label><input id="ORDER_PROP_{i}" name="ORDER_PROP_{i}" '
                             f'value="{esc(recipient[k])}"></label>'
                             for i, k in [(1, 'name'), (2, 'phone'), (3, 'email')])
            post_fields = "{name:document.querySelector('#ORDER_PROP_1').value,phone:document.querySelector('#ORDER_PROP_2').value,email:document.querySelector('#ORDER_PROP_3').value,comment:document.querySelector('#ORDER_DESCRIPTION').value}"
            step1 = '' if recipient['name'] else (
                '<div class="order-next" onclick="' + esc(self.js_fetch(
                    '/local/ajax/oneclickorder2.php', post_fields)) + '">'
                '<div class="butn">ПРОДОЛЖИТЬ ОФОРМЛЕНИЕ</div>'
                '<div class="order-privacy">Принимаю условия оферты и согласие на обработку данных</div></div>')
            confirm = self.js_fetch('/local/ajax/order3.php', "{action:'confirm'}", '''fetch('/contract/state').then(r=>r.json()).then(s=>{document.querySelector('.confirmation').innerHTML='<div class="popup_cart" data-id="'+s.number+'"><div class="popup_carttitle">Заказ №'+s.number+' cформирован</div><div class="popup_cartnum">Заказ создан, но пока не оплачен.</div></div>'})''')
            step2 = ('<div class="order-step-2"' + ('' if recipient['name'] else ' style="display:none"') + '>'
                     f'<label for="delivery-{self.data.delivery_id}"><input checked type="radio" '
                     f'id="delivery-{self.data.delivery_id}" name="DELIVERY_ID">{esc(self.data.shipping)}</label>'
                     f'<label for="pay-{self.data.payment_id}"><input checked type="radio" '
                     f'id="pay-{self.data.payment_id}" name="PAY_SYSTEM_ID">Наличными</label>'
                     '<div class="order-action"><a class="order_pay" href="#" onclick="event.preventDefault();'
                     + esc(confirm) + '">Оформить заказ</a></div></div>')
            return (f'<div class="order-page" data-o="{n}">' + self.basket(qty, 'order') +
                    '<div class="basket-checkout">' + self.totals(qty, 'order') +
                    '<div class="order-user">' + fields + '</div>'
                    f'<textarea id="ORDER_DESCRIPTION">{esc(recipient["comment"])}</textarea>' +
                    step1 + step2 + '<div class="confirmation"></div></div></div>')
        return '<h1>Контрактный каталог</h1>'

    def handle(self, handler):
        parsed = urlsplit(handler.path)
        with self.lock:
            sid, state = self.session(handler)
            payload = parse_qs(handler.rfile.read(int(handler.headers.get('Content-Length', 0))).decode())
            def get(key):
                return payload.get(key, [''])[0]

            if handler.command == 'POST' and parsed.path == '/personal/profile/':
                if get('USER_LOGIN') == self.account.email and get('USER_PASSWORD') == self.account.password:
                    self.user_cart += state['cart']
                    state['cart'] = 0
                    state['user'] = True
                    body = self.render('/personal/profile/', {}, state)
                else:
                    body = self.auth_form('Неверный логин или пароль.')
            elif handler.command == 'POST' and parsed.path == '/local/ajax/a_new_cart2.php':
                qty = int(get('count') or '0') if get('op') == 'add' else 0
                self.set_quantity(state, qty)
                body = '{}'
            elif handler.command == 'POST' and parsed.path == '/local/ajax/oneclickorder2.php':
                state['recipient'] = {k: get(k) for k in ('name', 'phone', 'email', 'comment')}
                body = '{}'
            elif handler.command == 'POST' and parsed.path == '/local/ajax/order3.php':
                if not state['user'] or not state['recipient'] or not self.quantity(state):
                    handler.send_error(400)
                    return
                if state['draft'] is None:
                    state['draft'] = str(100001 + len(self.orders))
                    self.orders[state['draft']] = {'recipient': state['recipient'].copy(),
                                                   'quantity': self.quantity(state)}
                body = '{}'
            elif parsed.path == '/contract/state':
                body = json.dumps({'number': state['draft']})
            else:
                body = self.render(parsed.path, parse_qs(parsed.query), state)
            is_json = body.startswith('{')
            handler.send_response(200)
            handler.send_header('Content-Type', 'application/json' if is_json else 'text/html; charset=utf-8')
            handler.send_header('Set-Cookie', f'contract_session={sid}; Path=/; HttpOnly; SameSite=Lax')
            handler.end_headers()
            handler.wfile.write((body if is_json else self.shell(body)).encode())


@contextmanager
def serve_contract(data):
    site = ContractSite(data)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            site.handle(self)

        def do_POST(self):
            site.handle(self)

        def log_message(self, *args):
            pass  # HTTP logs can expose recipient query strings and cookies.

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    site.url = f'http://127.0.0.1:{server.server_port}'
    try:
        yield site
    finally:
        server.shutdown()
        server.server_close()
        worker.join()

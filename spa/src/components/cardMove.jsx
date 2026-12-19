import { useEffect, useRef } from 'react';
import { flushSync } from 'react-dom';
import { ButtonBase } from '@mui/material';

/** The strip down a card's left edge, and the space a card with one leaves for it. */
const STRIP_WIDTH = 36;
export const CARD_WITH_STRIP = { position: 'relative', p: 1.5, pl: `${STRIP_WIDTH + 16}px` };

/** How a card looks while it is being moved. */
export const MOVING_CARD = {
  '&[data-moving]': { zIndex: 2, bgcolor: '#333', borderColor: 'rgba(255,255,255,0.5)', boxShadow: 8 },
};

const LIFT_AFTER = 3;    // px the mouse moves, with its button down, before a card lifts, so a click does not move it
const HOLD_MS = 250;     // how long a finger rests on the strip before a card lifts
const HOLD_SLACK = 5;    // px the finger may stray in that time: any more and it is not a hold
const SLIDE_MS = 100;    // how long cards take to make room, and the moved one to settle
const SCROLL_ZONE = 70;  // px from the top or bottom of the view where the page starts to scroll
const SCROLL_SPEED = 18; // px a frame at the very edge

/** While a card is moving, the pointer passing over the page must not select its text. */
function textSelection(on) {
  const { style } = document.documentElement;
  style.userSelect = on ? '' : 'none';
  style.webkitUserSelect = on ? '' : 'none';
  if (!on) window.getSelection()?.removeAllRanges();
}

/** The strip itself: a button as tall as the card. */
export function MoveStrip({ sx, ...props }) {
  return (
    <ButtonBase
      disableRipple
      sx={{
        position: 'absolute', left: 0, top: 0, bottom: 0, width: STRIP_WIDTH, borderRadius: '3px 0 0 3px',
        bgcolor: 'rgba(255,255,255,0.04)', borderRight: '1px solid rgba(255,255,255,0.08)', color: 'rgba(255,255,255,0.45)',
        '&:hover': { color: '#fff', bgcolor: 'rgba(255,255,255,0.1)' },
        '&:focus-visible': { color: '#fff', outline: '2px solid #90caf9', outlineOffset: '-2px' },
        ...sx,
      }}
      {...props}
    />
  );
}

/** What scrolls when a card is held near the edge of the view: a scrolling box around it, or the page. */
function scrollerOf(el) {
  for (let box = el.parentElement; box && box !== document.body && box !== document.documentElement; box = box.parentElement) {
    if (/auto|scroll/.test(getComputedStyle(box).overflowY) && box.scrollHeight > box.clientHeight) return box;
  }
  return document.scrollingElement;
}

/**
 * Moving the cards of a list into a new order: by dragging, or with the arrow keys on a card's strip.
 *
 * A card is dragged by its strip and by nothing else on it. With a mouse it lifts once the mouse has
 * moved a little. With a finger it lifts once the finger has rested on the strip, so a swipe that
 * happens to start there scrolls the page as it would anywhere else. The others make room as the
 * card passes them, the page scrolls while it is held near the top or bottom of the view, and
 * Escape puts it back.
 * The list is put in its new order only when the card is let go.
 *
 * @param {(ids: any[], moved: any) => void} onOrder Called with the cards' ids in their new order, and the id of the card that was moved.
 * @returns {{ card: (id) => object, strip: (id) => object }} The props for a card and for its strip.
 */
export function useCardMove(onOrder) {
  const cards = useRef(new Map()); // id -> the card's element
  const drag = useRef(null);
  const latest = useRef(onOrder);
  latest.current = onOrder;

  /** The cards as they are on the page now, top to bottom. */
  const measure = () => [...cards.current].map(([id, el]) => {
    const { top, height } = el.getBoundingClientRect();
    return { id, el, top, height };
  }).sort((a, b) => a.top - b.top);

  /** The list's new order is drawn at once, so the cards' shifts can be dropped in the same moment. */
  const putInOrder = (items, moved) => {
    flushSync(() => latest.current(items.map((item) => item.id), moved));
    for (const { el } of items) {
      el.style.transition = 'none';
      el.style.transform = '';
      delete el.dataset.moving;
    }
  };

  const follow = () => {
    const { items, from, me, y, startY, scroller, startScroll, room } = drag.current;
    const first = items[0];
    const last = items[items.length - 1];
    const moved = y - startY + scroller.scrollTop - startScroll;
    const by = Math.max(first.top - me.top, Math.min(last.top + last.height - me.top - me.height, moved));
    me.el.style.transform = `translateY(${by}px)`;

    let to = from;
    items.forEach((item, index) => {
      const middle = item.top + item.height / 2;
      if (index < from && me.top + by < middle) to = Math.min(to, index);
      if (index > from && me.top + me.height + by > middle) to = Math.max(to, index);
    });
    if (to === drag.current.to) return;
    drag.current.to = to;
    items.forEach((item, index) => {
      if (index === from) return;
      const shift = (index > from && index <= to ? -room : 0) + (index < from && index >= to ? room : 0);
      item.el.style.transition = `transform ${SLIDE_MS}ms`;
      item.el.style.transform = shift ? `translateY(${shift}px)` : '';
    });
  };

  /** From here on the card follows the pointer, starting from where the pointer is now. */
  const lift = () => {
    const now = drag.current;
    now.lifted = true;
    now.startY = now.y;
    now.startScroll = now.scroller.scrollTop;
    textSelection(false);
    now.me.el.style.transition = 'none';
    now.me.el.dataset.moving = '';
  };

  // Once a card is lifted the finger moves it, not the page. Safari only heeds a listener that was
  // there before the touch began, and React's own cannot stop a scroll, so each strip has this one.
  const holdPage = useRef((e) => { if (drag.current?.lifted) e.preventDefault(); });

  const scrollNearEdge = () => {
    const now = drag.current;
    if (!now || now.settling) return;
    // A card lifted near the edge and not moved yet leaves the page where it is.
    if (now.lifted && now.y !== now.startY) {
      const isPage = now.scroller === document.scrollingElement;
      const box = isPage ? { top: 0, bottom: window.innerHeight } : now.scroller.getBoundingClientRect();
      const above = box.top + SCROLL_ZONE - now.y;
      const below = now.y - (box.bottom - SCROLL_ZONE);
      const depth = Math.min(Math.max(above, below, 0), SCROLL_ZONE) / SCROLL_ZONE;
      if (depth > 0) {
        now.scroller.scrollTop += Math.ceil(depth * SCROLL_SPEED) * (above > 0 ? -1 : 1);
        follow();
      }
    }
    now.frame = requestAnimationFrame(scrollNearEdge);
  };

  const onEscape = (e) => { if (e.key === 'Escape') finish(false); };

  function finish(keep) {
    const now = drag.current;
    if (!now || now.settling) return;
    cancelAnimationFrame(now.frame);
    clearTimeout(now.hold);
    window.removeEventListener('keydown', onEscapeRef.current);
    if (!now.lifted) { drag.current = null; return; }
    now.settling = true;
    textSelection(true);
    const { items, from, me } = now;
    const to = keep ? now.to : from;
    const place = items[to];
    const by = to > from ? place.top + place.height - me.height - me.top : place.top - me.top;
    me.el.style.transition = `transform ${SLIDE_MS}ms`;
    me.el.style.transform = `translateY(${by}px)`;
    if (!keep) items.forEach((item) => { if (item !== me) item.el.style.transform = ''; });
    setTimeout(() => {
      const order = items.slice();
      order.splice(to, 0, order.splice(from, 1)[0]);
      drag.current = null;
      putInOrder(order, order[to].id);
    }, SLIDE_MS + 10);
  }
  const onEscapeRef = useRef(null);

  const onPointerDown = (id) => (e) => {
    if (e.button || drag.current) return;
    const items = measure();
    const from = items.findIndex((item) => item.id === id);
    if (from < 0) return;
    const me = items[from];
    // What a card takes up in the list: its height and the space between two cards.
    const space = items.length > 1 ? items[1].top - items[0].top - items[0].height : 0;
    const scroller = scrollerOf(me.el);
    drag.current = {
      items, from, to: from, me, room: me.height + space, scroller, startScroll: scroller.scrollTop, startY: e.clientY, y: e.clientY, lifted: false,
      hold: e.pointerType === 'mouse' ? null : setTimeout(lift, HOLD_MS),
    };
    e.currentTarget.setPointerCapture(e.pointerId);
    onEscapeRef.current = onEscape;
    window.addEventListener('keydown', onEscape);
    drag.current.frame = requestAnimationFrame(scrollNearEdge);
  };

  const onPointerMove = (e) => {
    const now = drag.current;
    if (!now || now.settling) return;
    now.y = e.clientY;
    if (!now.lifted) {
      const strayed = Math.abs(now.y - now.startY);
      if (now.hold) {
        if (strayed > HOLD_SLACK) finish(false);
        return;
      }
      if (strayed <= LIFT_AFTER) return;
      lift();
    }
    follow();
  };

  const onKeyDown = (id) => (e) => {
    const step = { ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (!step || drag.current) return;
    e.preventDefault();
    const order = measure();
    const from = order.findIndex((item) => item.id === id);
    const to = from + step;
    if (from < 0 || to < 0 || to >= order.length) return;
    order.splice(to, 0, order.splice(from, 1)[0]);
    putInOrder(order, id);
    e.currentTarget.focus();
    cards.current.get(id)?.scrollIntoView({ block: 'nearest' });
  };

  useEffect(() => () => {
    if (drag.current) {
      cancelAnimationFrame(drag.current.frame);
      clearTimeout(drag.current.hold);
      textSelection(true);
    }
    window.removeEventListener('keydown', onEscapeRef.current);
  }, []);

  return {
    card: (id) => ({
      ref: (el) => { if (el) cards.current.set(id, el); else cards.current.delete(id); },
    }),
    strip: (id) => ({
      ref: (el) => { el?.addEventListener('touchmove', holdPage.current, { passive: false }); },
      onPointerDown: onPointerDown(id),
      onPointerMove,
      onPointerUp: () => finish(true),
      onPointerCancel: () => finish(false),
      onKeyDown: onKeyDown(id),
    }),
  };
}

"""The loaf, drawn better.

The first loaf was a cat, but it was a cat with the head of a kitten
stuck on the front of it: the head was too big, the tucked paws were
hidden under the head, and the collar showed at the sides of the face
instead of under the chin, where it reads as red paint on her cheeks.

This draws it again:

  * the head is smaller and sunk further into the body;
  * the paws come out at the front corners, where a loaf's paws are;
  * the collar sits under the chin with the bell hanging from it;
  * and the whole loaf is a little larger, because it was sitting too
    small in the space the standing cat uses.
"""

from __future__ import annotations

import pathlib

WEB = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = WEB / name
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


HTML_OLD = """              <g class="pupa-loaf">
                <!-- the body: one low round mound -->
                <path class="cat-loaf-body" d="M22 112 C 22 80 30 63 45 62 C 60 63 68 80 68 112 C 56 117 34 117 22 112 Z" />
                <ellipse class="cat-loaf-belly" cx="45" cy="104" rx="19" ry="8" />

                <!-- the tail, curled round the front along the floor -->
                <g class="pupa-loaf-tail">
                  <path class="cat-tail-stem" d="M23 101 C 25 113 39 117 56 113 C 66 110 68 103 62 99.5 C 60 98 57.5 99 56.5 101" />
                  <circle class="cat-tail-tip" cx="56.5" cy="101" r="3.2" />
                </g>

                <!-- the collar, drawn behind the head so that only its
                     edges show, and the bell hanging at the side of
                     her neck where it falls when she lies down -->
                <path class="cat-collar" d="M19 88 Q37 102 55 88 L56 93 Q37 107 18 93 Z" />
                <circle class="cat-bell" cx="55.5" cy="95" r="2.3" />

                <!-- the head, sunk in front and tipped to one side -->
                <g class="pupa-loaf-head">
                  <g class="pupa-loaf-ears">
                    <path class="cat-ear" d="M25 81 L21 69 L33 75 Z" />
                    <path class="cat-ear-inner" d="M27.4 79 L25 72.6 L31 76.6 Z" />
                    <path class="cat-ear" d="M49 81 L53 69 L41 75 Z" />
                    <path class="cat-ear-inner" d="M46.6 79 L49 72.6 L43 76.6 Z" />
                  </g>
                  <ellipse class="cat-head" cx="37" cy="90" rx="15.5" ry="12.5" />
                  <ellipse class="cat-muzzle" cx="37" cy="94.5" rx="6" ry="4" />
                  <!-- her eyes are shut: two lines, not two eyes -->
                  <g class="pupa-loaf-eyes">
                    <path class="cat-eye-line" d="M28.5 87.5 Q32 90.5 35.5 87.5" />
                    <path class="cat-eye-line" d="M39 87.5 Q42.5 90.5 46 87.5" />
                  </g>
                  <ellipse class="cat-cheek" cx="25.5" cy="93" rx="3.6" ry="2.2" />
                  <ellipse class="cat-cheek" cx="48.5" cy="93" rx="3.6" ry="2.2" />
                  <path class="cat-nose" d="M37 92 L34.4 94.4 L39.6 94.4 Z" />
                  <path class="cat-mouth-line" d="M37 94.4 L37 96.4 M37 96.4 Q34.6 98.4 32.6 96.2 M37 96.4 Q39.4 98.4 41.4 96.2" />
                  <g class="cat-whiskers">
                    <path class="cat-whisker" d="M27 91 L19 89 M27 94 L19 95" />
                    <path class="cat-whisker" d="M47 91 L55 89 M47 94 L55 95" />
                  </g>
                </g>

                <!-- the front paws, tucked under her chin -->
                <ellipse class="cat-foot" cx="29" cy="104" rx="5.6" ry="2.9" />
                <ellipse class="cat-foot" cx="45" cy="105" rx="5.6" ry="2.9" />
              </g>
"""

HTML_NEW = """              <g class="pupa-loaf">
                <!-- the body: one low round mound -->
                <path class="cat-loaf-body" d="M22 112 C 22 80 30 63 45 62 C 60 63 68 80 68 112 C 56 117 34 117 22 112 Z" />
                <ellipse class="cat-loaf-belly" cx="37" cy="105" rx="15" ry="6.5" />

                <!-- the tail, curled round the front along the floor -->
                <g class="pupa-loaf-tail">
                  <path class="cat-tail-stem" d="M23 101 C 25 113 39 117 56 113 C 66 110 68 103 62 99.5 C 60 98 57.5 99 56.5 101" />
                  <circle class="cat-tail-tip" cx="56.5" cy="101" r="3.2" />
                </g>

                <!-- the collar, under her chin where a collar goes when
                     a cat lies down, with the bell hanging from it -->
                <path class="cat-collar" d="M26 100 Q37 109 48 100 L49 104 Q37 113 25 104 Z" />
                <circle class="cat-bell" cx="37" cy="109.5" r="2.4" />

                <!-- the head, sunk in front and tipped to one side -->
                <g class="pupa-loaf-head">
                  <g class="pupa-loaf-ears">
                    <path class="cat-ear" d="M26 85 L22.5 73 L34 79 Z" />
                    <path class="cat-ear-inner" d="M28.2 83 L26 76 L31.6 80 Z" />
                    <path class="cat-ear" d="M48 85 L51.5 73 L40 79 Z" />
                    <path class="cat-ear-inner" d="M45.8 83 L48 76 L42.4 80 Z" />
                  </g>
                  <ellipse class="cat-head" cx="37" cy="91" rx="13" ry="11" />
                  <ellipse class="cat-muzzle" cx="37" cy="96" rx="5.4" ry="3.6" />
                  <!-- her eyes are shut: two lines, not two eyes -->
                  <g class="pupa-loaf-eyes">
                    <path class="cat-eye-line" d="M30 88.5 Q33 91 36 88.5" />
                    <path class="cat-eye-line" d="M38 88.5 Q41 91 44 88.5" />
                  </g>
                  <ellipse class="cat-cheek" cx="25.5" cy="94" rx="3" ry="1.8" />
                  <ellipse class="cat-cheek" cx="48.5" cy="94" rx="3" ry="1.8" />
                  <path class="cat-nose" d="M37 93 L34.6 95.2 L39.4 95.2 Z" />
                  <path class="cat-mouth-line" d="M37 95.2 L37 97 M37 97 Q34.8 99 32.8 96.8 M37 97 Q39.2 99 41.2 96.8" />
                  <g class="cat-whiskers">
                    <path class="cat-whisker" d="M28 92 L20 90.5 M28 95 L20 96.5" />
                    <path class="cat-whisker" d="M46 92 L54 90.5 M46 95 L54 96.5" />
                  </g>
                </g>

                <!-- the front paws, tucked at the corners of the chest -->
                <ellipse class="cat-foot" cx="25" cy="104" rx="5" ry="2.6" />
                <ellipse class="cat-foot" cx="49" cy="105" rx="5" ry="2.6" />
                <path class="cat-toe" d="M23 103.4 L23 105.4 M27 103.4 L27 105.4 M47 104.4 L47 106.4 M51 104.4 L51 106.4" />
              </g>
"""

CSS_OLD = """.pupa-loaf {
  opacity: 0;
  pointer-events: none;
  transform-origin: 45px 115px;
}
"""

CSS_NEW = """.pupa-loaf {
  opacity: 0;
  pointer-events: none;
  /* The loaf sits in the space the standing cat uses, so it is drawn
   * a little larger: a cat folded up is shorter and wider, not
   * smaller. */
  transform-origin: 45px 117px;
  transform: scale(1.15);
}
"""

CSS_OLD_2 = """@keyframes pupa-loaf-breathe {
  0%, 100% { transform: scaleY(1) scaleX(1); }
  50% { transform: scaleY(1.024) scaleX(.993); }
}
"""

CSS_NEW_2 = """@keyframes pupa-loaf-breathe {
  0%, 100% { transform: scale(1.15) scaleY(1) scaleX(1); }
  50% { transform: scale(1.15) scaleY(1.024) scaleX(.993); }
}
.cat-toe {
  fill: none;
  stroke: var(--cat-line, rgba(90, 50, 20, .45));
  stroke-width: .7;
  stroke-linecap: round;
}
"""


def main() -> int:
    made = 0
    made += patch("index.html", HTML_OLD, HTML_NEW, "pupa-loaf-1")
    made += patch("styles.css", CSS_OLD, CSS_NEW, "pupa-loaf-2")
    made += patch("styles.css", CSS_OLD_2, CSS_NEW_2, "pupa-loaf-3")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

/* Game details: the facts beside the big cover, the buttons that stay at
 * the bottom right, and the applet-mode notice. */
#include "ui_internal.h"

static const hint dialog_hints[] = { { RSL_ACT_CONFIRM, -1, "OK" }, { RSL_ACT_BACK, -1, "Back" } };

static const hint detail_scroll_hints[] = {
    { RSL_ACT_HIDE_UI, -1, "Delete game" }, { RSL_ACT_UP, RSL_ACT_DOWN, "Scroll" },
    { RSL_ACT_CONFIRM, -1, "Select" }, { RSL_ACT_BACK, -1, "Back" },
};

static void sync_detail_dialog(int kind)
{
    int i = g.game;
    char text[512];
    if (kind == DLG_DELETE && i >= 0 && i < g.game_count) {
        const struct game_info *gi = &g.info[i];
        set_text(u.dialog_title, rsl_ui_tr("Delete game"));
        if (gi->is_zip) {
            snprintf(text, sizeof text, rsl_ui_tr("Delete archive \"%s\"?\n\nThis will remove games/%s (%.1f MB) from the SD card."),
                     title_of(i), g.games[i], (double)gi->zip_size / 1e6);
        } else {
            snprintf(text, sizeof text, rsl_ui_tr("Delete \"%s\"?\n\nThis will remove the games/%s folder and its assets from the SD card. Your saves (saves/) will be kept."),
                     title_of(i), g.games[i]);
        }
        lv_label_set_text(u.dialog_body, text);
        set_text(u.dialog_btn[DEL_CANCEL], "Cancel");
        lv_obj_set_width(u.dialog_btn[DEL_CANCEL], 180);
        lv_obj_set_hidden(u.dialog_btn[DEL_CANCEL], false);
        set_text(u.dialog_btn[DEL_CONFIRM], "Delete");
        lv_obj_set_width(u.dialog_btn[DEL_CONFIRM], 200);
        lv_obj_set_style_text_color(u.dialog_btn[DEL_CONFIRM], lv_color_hex(RED), 0);
        lv_obj_set_style_text_color(u.dialog_btn[DEL_CONFIRM], lv_color_hex(TEXT), LV_STATE_FOCUSED);
        u.dialog_n = DEL_COUNT;
    } else {
        set_text(u.dialog_title, rsl_ui_tr("Games need full memory"));
        snprintf(text, sizeof text, rsl_ui_tr("The loader was opened from the Album, as an applet with only %llu MiB of memory. Ren'Py games crash the whole console in this mode, so they do not start here.\n\nTo "
                 "play: close the loader, then hold R while opening any game from the HOME menu. The loader then starts with full memory."),
                 (unsigned long long)(g.mem_total >> 20));
        lv_label_set_text(u.dialog_body, text);
        lv_obj_set_hidden(u.dialog_btn[DEL_CANCEL], true);
        set_text(u.dialog_btn[0], "OK");
        lv_obj_set_width(u.dialog_btn[0], 240);
        lv_obj_set_style_text_color(u.dialog_btn[0], lv_color_hex(TEXT), 0);
        lv_obj_remove_local_style_prop(u.dialog_btn[0], LV_STYLE_TEXT_COLOR, LV_STATE_FOCUSED);
        u.dialog_n = 1;
    }
    u.dialog_focused = -1;
    u.dialog_kind_drawn = kind;
}

/* Applet-mode notice and delete-game confirmation share the modal dialog on the detail page. */
static void build_dialog(lv_obj_t *s)
{
    lv_obj_t *c = dialog_card(s);
    u.dialog_title = label(c, f_l, RED, "");
    u.dialog_body = para(c, f_m, TEXT, "");
    lv_obj_t *row = flex(c, LV_FLEX_FLOW_ROW, 20);
    make_room(row);
    u.dialog_btn[DEL_CANCEL] = button(row, rsl_ui_tr("Cancel"), 180);
    u.dialog_btn[DEL_CONFIRM] = button(row, rsl_ui_tr("OK"), 240);
    hints(flex(c, LV_FLEX_FLOW_ROW, 28), HINTS(dialog_hints));
    sync_detail_dialog(g.dialog_open ? g.dialog_kind : DLG_APPLET);
}

/* A play triangle filling the object, in its (inherited) text colour: the
 * console's text font has no ▶. */
static void draw_play(lv_event_t *e)
{
    lv_obj_t *o = lv_event_get_target_obj(e);
    lv_draw_triangle_dsc_t d;
    lv_area_t a;
    lv_obj_get_coords(o, &a);
    lv_draw_triangle_dsc_init(&d);
    d.color = lv_obj_get_style_text_color(o, 0);
    d.p[0].x = d.p[2].x = a.x1;
    d.p[0].y = a.y1;
    d.p[1].x = a.x2;
    d.p[1].y = (a.y1 + a.y2) / 2;
    d.p[2].y = a.y2;
    lv_draw_triangle(lv_event_get_layer(e), &d);
}

/* button() with a play icon before the text; both follow the focus colour. */
static lv_obj_t *play_button(lv_obj_t *parent, const char *text, int width)
{
    lv_obj_t *b = flex(parent, LV_FLEX_FLOW_ROW, 14);
    lv_obj_set_flex_align(b, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_text_color(b, lv_color_hex(TEXT), 0);
    lv_obj_add_style(b, &st_button, 0);
    focusable(b, NULL);
    lv_obj_add_style(b, &st_focus_fill, LV_STATE_FOCUSED);
    lv_obj_set_width(b, width);
    lv_obj_t *ic = box(b);
    lv_obj_set_size(ic, 16, 18);
    lv_obj_add_event_cb(ic, draw_play, LV_EVENT_DRAW_MAIN, NULL);
    lv_label_set_text(lv_label_create(b), text);
    return b;
}

/* Up and down on the detail page: the facts can run longer than the room
 * above the buttons. */
void ui_scroll(int dir)
{
    if (u.screen == SCR_DETAIL && u.info)
        lv_obj_scroll_by_bounded(u.info, 0, -dir * 160, LV_ANIM_ON);
}

void build_detail(lv_obj_t *s)
{
    int i = g.game;
    const struct game_info *gi = &g.info[i];
    const char *problem = !g.game_ok[i] ? rsl_ui_tr("this folder has no game/ folder inside. Copy the whole "
                                          "exported game folder.") : gi->problem;
    char buf[300];

    lv_obj_t *c = cover(s, i, BIG_COVER_W, BIG_COVER_H, detail_cover(i));
    lv_obj_set_style_clip_corner(c, true, 0);   /* the backdrop shows around the corners */
    lv_obj_set_pos(c, MARGIN, BODY_Y);

    /* Bottom right, whatever the length of the facts: the buttons, Launch last. */
    lv_obj_t *row = flex(s, LV_FLEX_FLOW_ROW, 12);
    make_room(row);
    u.items[DETAIL_PICTURE] = button(row, rsl_ui_tr("Change picture"), 132);
    u.items[DETAIL_CONTROLS] = button(row, rsl_ui_tr("Controller settings"), 132);
    u.items[DETAIL_SHORTCUT] = button(row, rsl_ui_tr("Add to HOME"), 156);
    u.items[DETAIL_LAUNCH] = play_button(row, gi->is_zip ? rsl_ui_tr("Unpack") :
                                         problem[0] ? rsl_ui_tr("Can't launch") : rsl_ui_tr("Launch"), 186);
    if (!gi->is_zip && problem[0]) {   /* dim even when focused */
        lv_obj_set_style_text_color(u.items[DETAIL_LAUNCH], lv_color_hex(DIM), 0);
        lv_obj_set_style_text_color(u.items[DETAIL_LAUNCH], lv_color_hex(DIM), LV_STATE_FOCUSED);
    }
    if (gi->is_zip) {
        for (int k = DETAIL_SHORTCUT; k < DETAIL_COUNT; k++) {
            lv_obj_set_style_text_color(u.items[k], lv_color_hex(DIM), 0);
            lv_obj_set_style_text_color(u.items[k], lv_color_hex(DIM), LV_STATE_FOCUSED);
        }
    }
    u.count = DETAIL_COUNT;
    lv_obj_align(row, LV_ALIGN_BOTTOM_RIGHT, -MARGIN, -(H - BODY_Y - BODY_H));
    lv_obj_update_layout(row);

    /* Right of the cover, above the buttons: what the manifest says. */
    int x = MARGIN + BIG_COVER_W + 40;
    lv_obj_t *col = u.info = flex(s, LV_FLEX_FLOW_COLUMN, 14);
    scrolls(col, LV_DIR_VER);
    lv_obj_set_pos(col, x, BODY_Y - 6);
    lv_obj_set_size(col, W - MARGIN - x, lv_obj_get_y(row) - 24 - (BODY_Y - 6));
    para(col, f_xl, TEXT, title_of(i));
    snprintf(buf, sizeof buf, "games/%s", g.games[i]);
    lv_obj_set_style_pad_bottom(label(col, f_s, DIM, buf), 6, 0);

    if (gi->is_zip) {
        snprintf(buf, sizeof buf, "%.1f MB", (double)gi->zip_size / 1e6);
        label(fact(col, rsl_ui_tr("Size")), f_m, TEXT, buf);
    } else {
        lv_obj_t *v = fact(col, "Ren'Py");
        label(v, f_m, TEXT, gi->renpy[0] ? gi->renpy : rsl_ui_tr("unknown"));
    }
    status_pill(fact(col, rsl_ui_tr("Status")), gi);
    lv_obj_t *v = fact(col, rsl_ui_tr("Runtime"));
    label(v, f_m, TEXT, gi->runtime[0] ? gi->runtime : rsl_ui_tr("none"));
    if (gi->runtime[0])
        pill(v, gi->runtime_ok ? GREEN : RED, gi->runtime_ok ? rsl_ui_tr("installed") : rsl_ui_tr("missing"));

    if (gi->is_zip) {
        note(col, AMBER, rsl_ui_tr("Select Unpack to extract game files, pack non-ASCII assets, and detect Ren'Py 7/8 runtime. The .zip is removed on success."));
    }
    if (gi->recompile)
        note(col, AMBER, "Ren'Py 7 game, recompiled from its .rpy sources for Ren'Py 8. Experimental.");
    if (!gi->is_zip && problem[0]) {
        snprintf(buf, sizeof buf, rsl_ui_tr("Can't start: %s"), problem);
        note(col, RED, buf);
    }
    if (gi->issues) {
        snprintf(buf, sizeof buf, gi->issues == 1 ? rsl_ui_tr("%d performance issues found by the importer:") :
                 rsl_ui_tr("%d performance issues found by the importer:"), gi->issues);
        lv_obj_t *n = note(col, AMBER, buf);
        for (int k = 0; k < gi->issues && k < 3; k++) {
            snprintf(buf, sizeof buf, "-  %s", gi->issue[k]);
            para(n, f_s, DIM, buf);
        }
        if (gi->issues > 3)
            label(n, f_s, DIM, rsl_ui_tr("-  ... see the importer's report"));
    }
    lv_obj_update_layout(col);
    if (lv_obj_get_scroll_bottom(col) > 0) {   /* longer than the room: say how to see the rest */
        u.hint = detail_scroll_hints;
        u.hint_n = (int)(sizeof detail_scroll_hints / sizeof detail_scroll_hints[0]);
        hints(u.hints, u.hint, u.hint_n);
    }
    build_dialog(s);
}

void update_detail(void)
{
    if (g.dialog_open && u.dialog_kind_drawn != g.dialog_kind)
        sync_detail_dialog(g.dialog_kind);
}

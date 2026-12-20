#ifndef RSL_UI_LOCALE_H
#define RSL_UI_LOCALE_H

/* The loader's interface text: every message is written in English at its call
 * site, so this is only the place messages pass through. */
const char *rsl_ui_tr(const char *text) __attribute__((format_arg(1)));

#endif

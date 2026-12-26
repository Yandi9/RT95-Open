/* SPDX-License-Identifier: MIT */
/* Routines of the stock firmware */
s_ch_step = 0x080045BD;
s_scan_stop = 0x08006399;
s_to_bcd = 0x080065E9;
s_vfo_step = 0x080066B1;
s_width = 0x08006F21;
s_freq = 0x08007471;
s_touch = 0x08007F35;
s_tone_scan = 0x08009DE1;
s_dtmf_rx = 0x0800A009;
s_dtmf_tx = 0x0800A0D9;
s_type_chan = 0x0800A1B1;
s_type_freq = 0x0800A245;
s_type_offs = 0x0800A2E1;
s_popup = 0x0800A369;
s_main_text = 0x0800A859;
s_redraw_all = 0x0800AC91;
s_sub_text = 0x0800CBED;
s_signal = 0x0800CDF9;
s_fill = 0x0800D2C5;
s_window = 0x0800D38D;
s_text = 0x0800E039;
s_textbox = 0x0800E19D;
s_center = 0x0800E315;
s_field = 0x0800E51D;
s_data = 0x0800E8F1;
s_cmd = 0x0800E931;
s_delay = 0x08010505;
s_step_scan = 0x080114E5;
s_tx_check = 0x08011E25;
s_redraw = 0x08011FE1;
s_dir_toggle = 0x08012D4D;
s_send = 0x08016715;
s_step_occ = 0x08016CDD;
s_wait = 0x08016E6D;
s_item = 0x0800F48D;
s_beep_on = 0x0800396D;
s_menu_item = 0x080069C1;
s_menu_text = 0x0800DC09;
s_post = 0x0800FC29;
s_from_bcd = 0x0800752D;
s_boot = 0x080142CD;
s_loop = 0x080126F5;
s_press = 0x08012FA9;

ENTRY(x_boot)
SECTIONS {
  .dead 0x0800D3E0 : { KEEP(*(.dead)) }
  ASSERT(SIZEOF(.dead) <= 108, "the patch format lets a patch replace 256 bytes of stock in all")
  . = 0x0801BC9C;
  .text : { *(.text .text.*) *(.rodata .rodata.*) . = ALIGN(4); }
  .data : { *(.data .data.*) }
  .bss : { *(.bss .bss.* COMMON) }
  ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == 0, "no static data allowed")
  /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}

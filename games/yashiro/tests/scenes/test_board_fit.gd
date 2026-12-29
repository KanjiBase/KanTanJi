extends GutTest
## The board is centred in the screen below the HUD strip, on any width and on 4:3, and never
## drawn larger than its designed size.


func test_the_board_is_centred_below_the_hud_on_every_screen() -> void:
	for screen: Vector2 in [Vector2(1920, 1080), Vector2(2400, 1080), Vector2(1920, 1440), Vector2(1280, 720)]:
		var fit: Rect2 = Battle.board_fit(screen)
		var drawn := Rect2(fit.position, Board.SIZE * fit.size.x)
		assert_true(Rect2(Vector2(0, Battle.HUD_STRIP), screen - Vector2(0, Battle.HUD_STRIP)).grow(0.5).encloses(drawn),
			"%s fits a %s screen" % [drawn, screen])
		assert_almost_eq(drawn.get_center().x, screen.x / 2.0, 0.5, "centred across %s" % screen)
		assert_lte(fit.size.x, Battle.BOARD_MAX_SCALE)


func test_a_wide_phone_keeps_the_designed_size() -> void:
	assert_almost_eq(Battle.board_fit(Vector2(2400, 1080)).size.x, Battle.BOARD_MAX_SCALE, 0.001)
	assert_almost_eq(Battle.board_fit(Vector2(1920, 1080)).position, Vector2(96, 104), Vector2(0.5, 0.5))

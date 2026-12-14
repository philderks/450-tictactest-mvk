package ch.bbw.m450.tictactoe.players;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;

import ch.bbw.m450.tictactoe.TicTacToeMain;
import ch.bbw.m450.tictactoe.TicTacToePlayer.Stone;
import org.junit.jupiter.api.Test;
import org.junitpioneer.jupiter.StdIo;
import org.junitpioneer.jupiter.StdOut;

class HumanPlayerTest {

	@Test
	@StdIo({" 4 ", "8"})
	void play_acceptsFieldNumberWithSurroundingSpaces(StdOut out) {
		var player = new HumanPlayer();
		assertThat(player.play(new Stone[TicTacToeMain.BOARD_SIZE], Stone.CROSS)).isEqualTo(4);
		assertThat(out.capturedString()).doesNotContain("Invalid input");
	}

	@Test
	@StdIo({"9", "4"})
	void play_namesTheRejectedField(StdOut out) {
		var player = new HumanPlayer();
		assertThat(player.play(new Stone[TicTacToeMain.BOARD_SIZE], Stone.CROSS)).isEqualTo(4);
		assertThat(out.capturedString()).contains("Field 9 is not available.");
	}

	@Test
	void play_readsConsecutiveMoves_whenAllInputIsAvailableAtOnce() {
		var input = new ByteArrayInputStream("4\n8\n".getBytes(StandardCharsets.UTF_8));
		var player = new HumanPlayer(input);
		var board = new Stone[TicTacToeMain.BOARD_SIZE];

		var first = player.play(board, Stone.CROSS);
		var second = player.play(board, Stone.CROSS);

		assertThat(first).as("first move").isEqualTo(4);
		assertThat(second).as("second move").isEqualTo(8);
	}

	@Test
	@StdIo({"4", "8"})
	void play_readsStdIn_andPrintsPromptForEachMove(StdOut out) {
		var player = new HumanPlayer();
		var board = new Stone[TicTacToeMain.BOARD_SIZE];

		assertThat(player.play(board, Stone.CROSS)).isEqualTo(4);
		assertThat(player.play(board, Stone.CIRCLE)).isEqualTo(8);

		assertThat(out.capturedLines())
				.filteredOn(line -> line.contains("where to put the next"))
				.containsExactly(
						"where to put the next CROSS? (0-8): ",
						"where to put the next CIRCLE? (0-8): ");
	}

	@Test
	void play_rejectsOutOfRangeAndOccupiedFields_untilAFreeFieldIsChosen() {
		var board = new Stone[TicTacToeMain.BOARD_SIZE];
		board[0] = Stone.CIRCLE;
		var input = new ByteArrayInputStream("-1\n9\n0\n8\n".getBytes(StandardCharsets.UTF_8));

		assertThat(new HumanPlayer(input).play(board, Stone.CROSS)).isEqualTo(8);
	}
}

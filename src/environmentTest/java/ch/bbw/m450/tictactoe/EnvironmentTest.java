package ch.bbw.m450.tictactoe;

import org.junit.jupiter.api.*;

import java.net.*;
import java.util.regex.Pattern;

import static org.junit.jupiter.api.Assertions.*;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

@Timeout(15)
class EnvironmentTest extends WebTarget {
	@Test
	@DisplayName("TZ-U01: Konsole, Direktlink und Backend-Abfrage bleiben im selben Origin")
	void sameBackend() {
		String console = base.resolve("/console/").toString();
		assertEquals(console, page.locator("#terminal").evaluate("el => el.src"));
		assertEquals(console, page.locator("#console-link").evaluate("el => el.href"));
		assertTrue(requests.contains(base.resolve("/backend-version.txt").toString()));
		assertTrue(requests.stream().allMatch(url -> url.startsWith(base.toString())), "Unexpected remote request");
	}

	@Test
	@DisplayName("TZ-U02: Staging-Hinweis genau auf staging sichtbar")
	void stagingLabel() {
		assertEquals("staging".equals(environment), Pattern.compile("(?i)\\bstaging\\b")
				.matcher(page.locator("body").innerText()).find());
	}

	@Test
	@DisplayName("TZ-U03: prod nimmt extern kein SSH auf TCP/22 an")
	void noPublicSsh() throws Exception {
		assumeTrue("prod".equals(environment));
		try (var socket = new Socket()) {
			socket.connect(new InetSocketAddress(base.getHost(), 22), 3000);
			fail("Port 22 accepts connections");
		} catch (ConnectException | SocketTimeoutException expected) {
			// Rejected or filtered; DNS and other network failures must fail the test.
		}
	}

	@Test
	@DisplayName("TZ-U04: prod zeigt keine Debugmeldungen, internen Pfade oder Stacktraces")
	void noInternalDetails() {
		assumeTrue("prod".equals(environment));
		var internal = Pattern.compile("(?i)\\b(debug|traceback|stacktrace|localhost|AWS_SECRET_ACCESS_KEY)\\b"
				+ "|127\\.0\\.0\\.1|/(opt|etc|var/lib)/tictactest|java\\.[\\w.]+Exception|at ch\\.bbw\\.");
		String text = page.locator("body").innerText() + "\n" + String.join("\n", diagnostics);
		assertFalse(internal.matcher(text).find(), "Internal details in UI or console");
	}
}

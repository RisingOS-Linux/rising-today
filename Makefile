PREFIX ?= /usr

install:
	install -Dm755 src/rising-today $(DESTDIR)$(PREFIX)/bin/rising-today
	mkdir -p $(DESTDIR)$(PREFIX)/lib/rising_today $(DESTDIR)$(PREFIX)/lib/rising_today/modules $(DESTDIR)$(PREFIX)/lib/rising_today/ui
	install -m644 src/rising_today/*.py $(DESTDIR)$(PREFIX)/lib/rising_today/
	install -m644 src/rising_today/modules/*.py $(DESTDIR)$(PREFIX)/lib/rising_today/modules/
	install -m644 src/rising_today/ui/*.py $(DESTDIR)$(PREFIX)/lib/rising_today/ui/
	install -Dm644 assets/rising-today.desktop $(DESTDIR)$(PREFIX)/share/applications/rising-today.desktop
	install -Dm644 assets/icons/rising-today.svg $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/rising-today.svg
	install -Dm644 locale/en/LC_MESSAGES/rising-today.mo $(DESTDIR)$(PREFIX)/share/locale/en/LC_MESSAGES/rising-today.mo

uninstall:
	rm -f $(DESTDIR)$(PREFIX)/bin/rising-today
	rm -rf $(DESTDIR)$(PREFIX)/lib/rising_today
	rm -f $(DESTDIR)$(PREFIX)/share/applications/rising-today.desktop
	rm -f $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/rising-today.svg
	rm -f $(DESTDIR)$(PREFIX)/share/locale/en/LC_MESSAGES/rising-today.mo

deb:
	dpkg-buildpackage -us -uc -b

.PHONY: install uninstall deb

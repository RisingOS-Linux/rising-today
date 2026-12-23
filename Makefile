# La lista de archivos a instalar está en debian/install
DOMAIN = rising-today
MO = locale/en/LC_MESSAGES/$(DOMAIN).mo
POT = po/$(DOMAIN).pot
SOURCES = src/rising-today $(sort $(shell find src/rising_today -name '*.py'))

all: mo

mo: $(MO)

$(MO): po/en.po
	mkdir -p $(dir $@)
	msgfmt --check-format -o $@ $<

# Actualiza po/en.po con los textos del código
po:
	xgettext --language=Python --from-code=UTF-8 --package-name=$(DOMAIN) -o $(POT) $(SOURCES)
	msgmerge --update --backup=none po/en.po $(POT)

clean:
	rm -f $(MO) $(POT)

deb:
	dpkg-buildpackage -us -uc -b

.PHONY: all mo po clean deb

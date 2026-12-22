# La lista de archivos a instalar está en debian/install
all:

deb:
	dpkg-buildpackage -us -uc -b

.PHONY: all deb

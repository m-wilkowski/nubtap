# COPR builds the source RPM from the checked-out commit.
srpm:
	dnf -y install git rpm-build
	git config --global --add safe.directory "$$PWD"
	VERSION=$$(rpmspec -q --srpm --qf "%{version}" packaging/nubtap.spec) && \
	git archive --prefix=nubtap-$$VERSION/ -o $(outdir)/nubtap-$$VERSION.tar.gz HEAD && \
	rpmbuild -bs --define "_sourcedir $(outdir)" --define "_srcrpmdir $(outdir)" packaging/nubtap.spec

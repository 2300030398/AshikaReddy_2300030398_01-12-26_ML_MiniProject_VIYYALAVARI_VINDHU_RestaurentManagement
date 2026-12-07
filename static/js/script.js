
// ==========================================
// VIYYALAVARI VINDHU - JAVASCRIPT
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    // 1. MOBILE NAVIGATION

    const menuToggle = document.getElementById("menuToggle");
    const navLinks = document.getElementById("navLinks");
    const navItems = document.querySelectorAll(".nav-link");

    menuToggle.addEventListener("click", function () {

        navLinks.classList.toggle("open");
        menuToggle.classList.toggle("active");

        const isExpanded = navLinks.classList.contains("open");

        menuToggle.setAttribute("aria-expanded", isExpanded);

    });


    // Close mobile menu after clicking a link

    navItems.forEach(function (link) {

        link.addEventListener("click", function () {

            navLinks.classList.remove("open");
            menuToggle.classList.remove("active");

            menuToggle.setAttribute("aria-expanded", "false");

        });

    });


    // 2. NAVBAR SCROLL EFFECT

    const navbar = document.getElementById("navbar");

    function handleNavbarScroll() {

        if (window.scrollY > 50) {
            navbar.classList.add("scrolled");
        } else {
            navbar.classList.remove("scrolled");
        }

    }

    window.addEventListener("scroll", handleNavbarScroll, {
        passive: true
    });

    handleNavbarScroll();


    // 3. SCROLL REVEAL ANIMATIONS

    const revealElements = document.querySelectorAll(".reveal");

    const revealObserver = new IntersectionObserver(
        function (entries, observer) {

            entries.forEach(function (entry) {

                if (entry.isIntersecting) {

                    entry.target.classList.add("visible");

                    observer.unobserve(entry.target);

                }

            });

        },
        {
            threshold: 0.12
        }
    );

    revealElements.forEach(function (element) {
        revealObserver.observe(element);
    });


    // 4. BACK TO TOP BUTTON

    const backToTop = document.getElementById("backToTop");

    function handleBackToTop() {

        if (window.scrollY > 400) {
            backToTop.classList.add("show");
        } else {
            backToTop.classList.remove("show");
        }

    }

    window.addEventListener("scroll", handleBackToTop, {
        passive: true
    });

    handleBackToTop();

    backToTop.addEventListener("click", function () {

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });

    });


    // 5. ACTIVE NAVIGATION BASED ON SECTION

    const sections = document.querySelectorAll(
        "#home, #menu, #about, #contact"
    );

    const sectionObserver = new IntersectionObserver(
        function (entries) {

            entries.forEach(function (entry) {

                if (entry.isIntersecting) {

                    const currentId = entry.target.getAttribute("id");

                    navItems.forEach(function (link) {

                        link.classList.remove("active");

                        if (
                            link.getAttribute("href") === "#" + currentId
                        ) {
                            link.classList.add("active");
                        }

                    });

                }

            });

        },
        {
            rootMargin: "-35% 0px -55% 0px"
        }
    );

    sections.forEach(function (section) {
        sectionObserver.observe(section);
    });


    // 6. CLOSE MOBILE MENU WHEN CLICKING OUTSIDE

    document.addEventListener("click", function (event) {

        const clickedInsideMenu = navLinks.contains(event.target);
        const clickedToggle = menuToggle.contains(event.target);

        if (!clickedInsideMenu && !clickedToggle) {

            navLinks.classList.remove("open");
            menuToggle.classList.remove("active");

            menuToggle.setAttribute("aria-expanded", "false");

        }

    });


    console.log("Viyyala Vari Vindhu homepage loaded successfully!");

});

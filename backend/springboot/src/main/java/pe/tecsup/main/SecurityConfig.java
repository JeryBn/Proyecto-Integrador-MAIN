package pe.tecsup.main;
import org.springframework.context.annotation.*;
import org.springframework.security.authentication.ProviderManager;
import org.springframework.security.authentication.dao.DaoAuthenticationProvider;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.util.matcher.AntPathRequestMatcher;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.annotation.Order;
import org.springframework.security.web.csrf.HttpSessionCsrfTokenRepository;
import pe.tecsup.main.community.IdentityService;
@Configuration
public class SecurityConfig {
    @Bean PasswordEncoder encoder(){return new BCryptPasswordEncoder();}
    @Bean HttpSessionCsrfTokenRepository csrfRepository(){ return new HttpSessionCsrfTokenRepository(); }
    @Bean org.springframework.security.core.session.SessionRegistry sessionRegistry(){return new org.springframework.security.core.session.SessionRegistryImpl();}
    @Bean org.springframework.security.web.session.HttpSessionEventPublisher sessionEvents(){return new org.springframework.security.web.session.HttpSessionEventPublisher();}
    @Bean @Order(1) SecurityFilterChain administrativeSecurity(HttpSecurity http, HttpSessionCsrfTokenRepository csrfRepository, org.springframework.jdbc.core.JdbcTemplate db,
            @Value("${main.admin.legacy-enabled:false}") boolean legacyEnabled) throws Exception {
        if(!legacyEnabled){
            http.securityMatcher("/api/admin/**","/moderation.html","/moderation.js","/moderation.css")
                .authorizeHttpRequests(a->a.anyRequest().denyAll())
                .exceptionHandling(e->e.authenticationEntryPoint((req,res,ex)->adminError(res,410,"ADMIN_MOVED_TO_DJANGO"))
                    .accessDeniedHandler((req,res,ex)->adminError(res,410,"ADMIN_MOVED_TO_DJANGO")));
            return http.build();
        }
        http.addFilterBefore(new pe.tecsup.main.community.SharedIdentityFilter(db, false), org.springframework.security.web.authentication.logout.LogoutFilter.class);
        http.securityMatcher("/api/admin/**","/moderation.html","/moderation.js","/moderation.css")
                .csrf(c -> c.csrfTokenRepository(csrfRepository))
                .authorizeHttpRequests(a -> a.requestMatchers("/api/admin/csrf", "/api/admin/login").permitAll().anyRequest().hasRole("ADMIN"))
                .formLogin(f -> f.loginProcessingUrl("/api/admin/login")
                        .successHandler((req,res,auth) -> {
                            // ALUMNO credentials must never grant an administrative session.
                            if (auth.getAuthorities().stream().noneMatch(g -> g.getAuthority().equals("ROLE_ADMIN"))) {
                                new org.springframework.security.web.authentication.logout.SecurityContextLogoutHandler().logout(req,res,auth);
                                adminError(res,403,"FORBIDDEN");
                            } else {
                                res.setContentType("application/json;charset=UTF-8");
                                res.getWriter().write("{\"rol\":\"ADMIN\"}");
                            }
                        })
                        .failureHandler((req,res,ex) -> adminError(res,401,"INVALID_CREDENTIALS")))
                .logout(l -> l.logoutUrl("/api/admin/logout").logoutSuccessHandler((req,res,auth) -> {
                    res.setContentType("application/json;charset=UTF-8"); res.getWriter().write("{\"message\":\"Sesión finalizada\"}");
                }))
                .exceptionHandling(e -> e.authenticationEntryPoint((req,res,ex) -> adminError(res,401,"UNAUTHENTICATED"))
                        .accessDeniedHandler((req,res,ex) -> adminError(res,403,"FORBIDDEN")));
        http.sessionManagement(s -> s.maximumSessions(-1).sessionRegistry(sessionRegistry())
                .expiredSessionStrategy(event -> adminError(event.getResponse(),401,"SESSION_EXPIRED")));
        return http.build();
    }
    private static void adminError(jakarta.servlet.http.HttpServletResponse res,int status,String code) throws java.io.IOException {
        res.setStatus(status); res.setContentType("application/json;charset=UTF-8");
        res.getWriter().write("{\"error\":{\"code\":\""+code+"\",\"message\":\"Acceso rechazado\"}}");
    }
    @Bean @Order(2) SecurityFilterChain security(HttpSecurity http, HttpSessionCsrfTokenRepository csrfRepository,
            org.springframework.jdbc.core.JdbcTemplate db, IdentityService identities, PasswordEncoder encoder) throws Exception {
        var schoolProvider = new DaoAuthenticationProvider();
        schoolProvider.setUserDetailsService(identities::loadSchoolUserByUsername);
        schoolProvider.setPasswordEncoder(encoder);
        // A manager without a parent cannot fall back to the general identity provider.
        http.authenticationManager(new ProviderManager(schoolProvider));
        http.addFilterBefore(new pe.tecsup.main.community.SharedIdentityFilter(db, true), org.springframework.security.web.authentication.logout.LogoutFilter.class);
        http.csrf(c -> c.csrfTokenRepository(csrfRepository));
        http.authorizeHttpRequests(a->a.requestMatchers("/login.html","/login-token","/app.css","/login.js","/bienvenida.html","/school-public.css","/school-public.js","/favicon.ico","/favicon.svg","/error",
                        "/admin.html","/assets/**","/diseno/**","/actuator/health","/api/access/**").permitAll()
                        .requestMatchers("/api/actividades/**").hasRole("ALUMNO")
                        .anyRequest().hasAnyRole("ALUMNO","DOCENTE","FAMILIAR"))
                .formLogin(f->f.loginPage("/login.html").loginProcessingUrl("/login").defaultSuccessUrl("/",true).failureUrl("/login.html?error"))
                .logout(l->l.logoutUrl("/logout").logoutSuccessUrl("/login.html?salida"))
                .exceptionHandling(e->e.defaultAuthenticationEntryPointFor((req,res,ex)->res.sendError(401),new AntPathRequestMatcher("/api/**")));
        http.sessionManagement(s -> s.maximumSessions(-1).sessionRegistry(sessionRegistry())
                .expiredSessionStrategy(event -> adminError(event.getResponse(),401,"SESSION_EXPIRED")));
        return http.build();
    }
}

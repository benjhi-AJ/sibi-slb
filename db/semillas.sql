-- Datos iniciales (se pueden ejecutar varias veces sin duplicar)
INSERT INTO rol (nombre) VALUES ('administrador'), ('docente') ON CONFLICT (nombre) DO NOTHING;
INSERT INTO categoria (nombre) VALUES ('Alfabeto'), ('Números'), ('Saludos'), ('Frases') ON CONFLICT (nombre) DO NOTHING;

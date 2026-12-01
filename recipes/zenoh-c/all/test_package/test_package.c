#include <stdio.h>

#include "zenoh.h"

int main(void) {
    z_owned_config_t config;
    if (z_config_default(&config) != Z_OK) {
        fprintf(stderr, "z_config_default failed\n");
        return 1;
    }
    z_drop(z_move(config));
    printf("zenoh-c config created and dropped\n");
    return 0;
}
